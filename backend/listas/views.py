"""Endpoints autenticados para gestionar listas e ítems del usuario."""

import hashlib
import logging
import time
from collections import defaultdict
from typing import ClassVar

from django.db import IntegrityError, transaction
from django.db.models import (
    BigIntegerField,
    Case,
    CharField,
    Count,
    Exists,
    ExpressionWrapper,
    F,
    Func,
    IntegerField,
    Max,
    OuterRef,
    Q,
    Subquery,
    Value,
    When,
    Window,
)
from django.db.models.functions import (
    Cast,
    Coalesce,
    Collate,
    Concat,
    Lower,
    LPad,
    NullIf,
    RowNumber,
)
from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from catalogo.models import ProduccionAudiovisual, ProduccionTraduccion, TipoProduccion
from catalogo.presupuesto import TopesTMDBMixin
from catalogo.services import similares
from catalogo.services.adapter import tmdb_a_dominio
from catalogo.services.embeddings import MODEL_VERSION
from catalogo.services.explore import NOTAS
from catalogo.services.fallback import servicio_localizado
from catalogo.services.idioma_tmdb import idioma_tmdb
from catalogo.services.materialization import materializar
from catalogo.services.recomendado import TIPO_TMDB, vistos
from catalogo.services.tmdb import get_catalog_service
from catalogo.services.traducciones import texto_localizado
from filmai.errores.base import ExcepcionAPI
from filmai.errores.validacion import ErrorValidacion
from filmai.idioma import idioma_efectivo
from filmai.throttles import EscrituraThrottle

from .exceptions import (
    ItemDuplicado,
    ListaPredeterminadaProtegida,
    NombreListaDuplicado,
)
from .models import (
    MAX_ITEMS_POR_LISTA,
    MAX_LISTAS_PERSONALIZADAS,
    ClaveLista,
    Lista,
    Tiene,
    TipoLista,
)
from .pagination import ListaItemCursorPagination
from .serializers import (
    AgregarItemSerializer,
    EstadoSerializer,
    ListaItemSerializer,
    ListaItemsQuerySerializer,
    ListaResumenSerializer,
    NombreListaSerializer,
    OrdenListasSerializer,
    PertenenciaQuerySerializer,
)
from .services import CLAVES_DE_ESTADO, poner_estado

logger = logging.getLogger(__name__)

_ORDEN_PREDETERMINADAS = Case(
    When(clave=ClaveLista.FAVORITOS, tipo=TipoLista.PREDETERMINADA, then=Value(0)),
    When(clave=ClaveLista.PENDIENTES, tipo=TipoLista.PREDETERMINADA, then=Value(1)),
    When(clave=ClaveLista.VIENDO, tipo=TipoLista.PREDETERMINADA, then=Value(2)),
    When(clave=ClaveLista.VISTAS, tipo=TipoLista.PREDETERMINADA, then=Value(3)),
    default=Value(4),
    output_field=IntegerField(),
)

# Política visual de la ListCard. Cambiar este valor ajusta la cantidad máxima
# que expone la API, sin convertirlo en una preferencia del cliente HTTP.
_MAX_PREVIEW_POSTERS = 5


def _listas_del_usuario(request, *, pertenencia=None):
    """Lista resúmenes con contadores, preview y pertenencia opcional."""
    listas = (
        Lista.objects.filter(usuario=request.user, activa=True)
        .annotate(
            cantidad_items=Count("items"),
            cantidad_peliculas=Count(
                "items", filter=Q(items__produccion__tipo=TipoProduccion.PELICULA)
            ),
            cantidad_series=Count(
                "items", filter=Q(items__produccion__tipo=TipoProduccion.SERIE)
            ),
        )
        .annotate(orden_predeterminada=_ORDEN_PREDETERMINADAS)
        # Las predeterminadas, fijas adelante; las personalizadas, en el orden
        # que eligió el usuario (L-02).
        .order_by("orden_predeterminada", "orden", "id")
    )

    if pertenencia is not None:
        id_tmdb, tipo = pertenencia
        item = Tiene.objects.filter(
            lista_id=OuterRef("pk"),
            produccion__id_tmdb=id_tmdb,
            produccion__tipo=tipo,
        )
        listas = listas.annotate(
            contiene=Exists(item),
            item_id=Subquery(item.values("pk")[:1]),
            fecha_item=Subquery(item.values("fecha_agregado")[:1]),
        )

    return list(listas)


def _agregar_previews(listas, idioma=None):
    """Adjunta hasta el máximo configurado de pósters recientes por lista."""
    if not listas:
        return

    previews = (
        Tiene.objects.filter(
            lista_id__in=[lista.pk for lista in listas], produccion__poster__gt=""
        )
        .select_related("produccion")
        .prefetch_related("produccion__traducciones")
        .annotate(
            posicion=Window(
                expression=RowNumber(),
                partition_by=[F("lista_id")],
                order_by=[F("fecha_agregado").desc(), F("id").desc()],
            )
        )
        .filter(posicion__lte=_MAX_PREVIEW_POSTERS)
        .order_by("lista_id", "posicion")
    )
    posters = defaultdict(list)
    for item in previews:
        posters[item.lista_id].append(
            texto_localizado(item.produccion, "poster", idioma)
        )
    for lista in listas:
        lista.preview_posters = posters[lista.pk]


def _resumen_response(listas, *, incluir_pertenencia=False, idioma=None):
    _agregar_previews(listas, idioma)
    return ListaResumenSerializer(
        listas,
        many=True,
        context={"incluir_pertenencia": incluir_pertenencia},
    ).data


def _techo_de_items():
    return ExcepcionAPI(
        "list_items_limit_reached", parametros={"maxItems": MAX_ITEMS_POR_LISTA}
    )


def _lista_propia(request, lista_id):
    return get_object_or_404(
        Lista.objects.filter(usuario=request.user, activa=True), pk=lista_id
    )


def _proteger_lista_predeterminada(lista):
    if lista.tipo == TipoLista.PREDETERMINADA:
        raise ListaPredeterminadaProtegida


class ListasView(APIView):
    """Lista y crea listas del usuario autenticado."""

    # Límite común de escrituras (26/10/2026); las lecturas no cuentan.
    throttle_classes: ClassVar[list] = [EscrituraThrottle]

    def get(self, request):
        parametros = request.query_params
        consultar_pertenencia = "id_tmdb" in parametros or "tipo" in parametros
        pertenencia = None
        if consultar_pertenencia:
            serializer = PertenenciaQuerySerializer(data=parametros)
            serializer.is_valid(raise_exception=True)
            pertenencia = (
                serializer.validated_data["id_tmdb"],
                tmdb_a_dominio(serializer.validated_data["tipo"]),
            )

        listas = _listas_del_usuario(request, pertenencia=pertenencia)
        return Response(
            _resumen_response(
                listas,
                incluir_pertenencia=consultar_pertenencia,
                idioma=idioma_efectivo(request),
            )
        )

    def post(self, request):
        serializer = NombreListaSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        personalizadas = Lista.objects.filter(
            usuario=request.user, tipo=TipoLista.PERSONALIZADA
        ).count()
        if personalizadas >= MAX_LISTAS_PERSONALIZADAS:
            raise ExcepcionAPI(
                "list_limit_reached", parametros={"maxLists": MAX_LISTAS_PERSONALIZADAS}
            )
        try:
            with transaction.atomic():
                # La nueva va al final de las personalizadas, como en el canvas.
                ultima = Lista.objects.filter(
                    usuario=request.user, tipo=TipoLista.PERSONALIZADA
                ).aggregate(maximo=Max("orden"))["maximo"]
                lista = Lista.objects.create(
                    usuario=request.user,
                    nombre=serializer.validated_data["nombre"],
                    tipo=TipoLista.PERSONALIZADA,
                    orden=(ultima or 0) + 1,
                )
        except IntegrityError:
            raise NombreListaDuplicado from None

        lista.cantidad_items = lista.cantidad_peliculas = lista.cantidad_series = 0
        lista.preview_posters = []
        return Response(
            ListaResumenSerializer(lista).data, status=status.HTTP_201_CREATED
        )


def _resumen_de(request, lista_id):
    """El resumen de una lista propia, con contadores y preview."""
    _lista_propia(request, lista_id)
    lista = next(
        resumen for resumen in _listas_del_usuario(request) if resumen.pk == lista_id
    )
    return _resumen_response([lista], idioma=idioma_efectivo(request))[0]


class ListasOrdenView(APIView):
    """Guarda el orden de las listas personalizadas (L-02).

    Recibe los ids en el orden nuevo y devuelve todas las listas como
    `GET /api/lists/`. Es tolerante con lo que pudo cambiar en otra pestaña: los
    ids que ya no existen (o que no son del usuario) se ignoran, y las
    personalizadas que no vinieron quedan al final en su orden anterior. Así una
    lista recién creada en otra pestaña no hace fallar el reordenamiento.
    """

    # Límite común de escrituras (26/10/2026); las lecturas no cuentan.
    throttle_classes: ClassVar[list] = [EscrituraThrottle]

    def put(self, request):
        serializer = OrdenListasSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ids = serializer.validated_data["ids"]

        with transaction.atomic():
            propias = list(
                Lista.objects.select_for_update()
                .filter(usuario=request.user, tipo=TipoLista.PERSONALIZADA)
                .order_by("orden", "id")
            )
            por_id = {lista.pk: lista for lista in propias}
            pedidas = [por_id[pk] for pk in ids if pk in por_id]
            # Un solo `set`: armarlo dentro de la comprensión lo recalculaba por
            # cada lista (costo cuadrático, revisión del 24/10/2026).
            pedidos = set(ids)
            resto = [lista for lista in propias if lista.pk not in pedidos]
            for posicion, lista in enumerate(pedidas + resto, start=1):
                lista.orden = posicion
            Lista.objects.bulk_update(propias, ["orden"])

        return Response(
            _resumen_response(
                _listas_del_usuario(request), idioma=idioma_efectivo(request)
            )
        )


class ListaDetailView(APIView):
    """Lee, renombra o elimina una lista propia.

    `GET` sirve a las predeterminadas también: el detalle (L-03) y la miga
    «Lists > {nombre}» de la ficha (`?from=list-{id}`) lo necesitan para todas.
    """

    # Límite común de escrituras (26/10/2026); las lecturas no cuentan.
    throttle_classes: ClassVar[list] = [EscrituraThrottle]

    def get(self, request, lista_id):
        return Response(_resumen_de(request, lista_id))

    def put(self, request, lista_id):
        lista = _lista_propia(request, lista_id)
        _proteger_lista_predeterminada(lista)
        serializer = NombreListaSerializer(
            data=request.data,
            context={"request": request, "lista_id": lista.pk},
        )
        serializer.is_valid(raise_exception=True)
        lista.nombre = serializer.validated_data["nombre"]
        try:
            with transaction.atomic():
                lista.save(update_fields=["nombre"])
        except IntegrityError:
            raise NombreListaDuplicado from None

        return Response(_resumen_de(request, lista.pk))

    def delete(self, request, lista_id):
        lista = _lista_propia(request, lista_id)
        _proteger_lista_predeterminada(lista)
        lista.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class EstadoView(TopesTMDBMixin, APIView):
    """`PUT /api/lists/status/`: cambia el estado de un título de una sola vez.

    Recibe `{id_tmdb, tipo, estado}` con `estado` en `pendientes`, `viendo`,
    `vistas` o `null` (sin estado). Es atómico: saca el título de las otras dos
    listas de estado y lo pone en la pedida en una transacción, así el cliente
    no arma el cambio con un DELETE y un POST que pueden quedar a medias. Sirve
    también de Undo: el toast manda el `estado_anterior` que recibió.

    Responde `{estado, estado_anterior, listas}`. `listas` es lo mismo que
    `GET /api/lists/?id_tmdb=&tipo=` (con `contiene` e `item_id` por lista), para
    que la ficha actualice sus listas sin otro pedido. Un `estado` repetido es
    inocuo: devuelve 200 (OK) con `estado_anterior` igual a `estado`.

    Materializa el título si no está en el catálogo, como al agregarlo a una
    lista; sacar el estado no llama a TMDB.
    """

    # Límite común de escrituras (26/10/2026); las lecturas no cuentan.
    throttle_classes: ClassVar[list] = [EscrituraThrottle]

    @extend_schema(request=EstadoSerializer)
    def put(self, request):
        serializer = EstadoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        id_tmdb = serializer.validated_data["id_tmdb"]
        tipo = serializer.validated_data["tipo"]
        estado = serializer.validated_data["estado"]

        if estado is None:
            # Quitar el estado no necesita el título en el catálogo: si no está,
            # no tiene estado y no hay nada que quitar.
            produccion = ProduccionAudiovisual.objects.filter(
                id_tmdb=id_tmdb, tipo=tmdb_a_dominio(tipo)
            ).first()
        else:
            produccion = materializar(id_tmdb, tipo)

        anterior = None
        if produccion is not None:
            anterior, _ = poner_estado(
                request.user,
                produccion,
                estado,
                fecha_agregado=serializer.validated_data.get("fecha_agregado"),
            )

        listas = _listas_del_usuario(
            request, pertenencia=(id_tmdb, tmdb_a_dominio(tipo))
        )
        return Response(
            {
                "estado": estado,
                "estado_anterior": anterior,
                "listas": _resumen_response(
                    listas, incluir_pertenencia=True, idioma=idioma_efectivo(request)
                ),
            }
        )


class _Unaccent(Func):
    """`unaccent()` de PostgreSQL (la extensión ya está instalada para `__unaccent`)."""

    function = "UNACCENT"
    output_field = CharField()


# Un cursor necesita un criterio único: la nota y el título se combinan con el
# id del ítem en una sola clave, como `clave_nota` en «Mis reseñas».
_ORDENES_ITEMS = {
    "agregado-desc": ("-fecha_agregado", "-id"),
    "agregado-asc": ("fecha_agregado", "id"),
    "titulo-asc": ("clave_titulo",),
    "nota-desc": ("-clave_nota",),
    "nota-asc": ("clave_nota",),
}

_CALIFICADA = Q(produccion__calificacion_promedio__gt=0)


def _filtrar_items(items, datos):
    """Aplica búsqueda, tipo y tramo de nota de TMDB al detalle de una lista."""
    q = (datos.get("q") or "").strip()
    if q:
        # Mismo criterio que «Mis reseñas»: título canónico o traducido, sin
        # acentos ni mayúsculas, con `Exists` para no repetir ítems.
        traducido = ProduccionTraduccion.objects.filter(
            produccion=OuterRef("produccion"), titulo__unaccent__icontains=q
        )
        items = items.filter(
            Q(produccion__titulo__unaccent__icontains=q) | Exists(traducido)
        )
    if "clase" in datos:
        items = items.filter(produccion__tipo=tmdb_a_dominio(datos["clase"]))
    if "nota" in datos:
        # Un título sin nota de TMDB no entra en ningún tramo, tampoco en
        # «Below 5» (decisión del 15/10/2026).
        minimo, maximo = NOTAS[datos["nota"]]
        items = items.filter(_CALIFICADA)
        if minimo is not None:
            items = items.filter(produccion__calificacion_promedio__gte=minimo)
        if maximo is not None:
            items = items.filter(produccion__calificacion_promedio__lte=maximo)
    return items


def _anotar_clave_orden(items, orden, idioma):
    """Anota la clave única que usa el cursor para ordenar por nota o por título."""
    if orden.startswith("nota"):
        # Nota por 1000 (TMDB trae tres decimales) seguida del id del ítem. Sin
        # nota, el título queda al final en los dos sentidos.
        sin_nota = -1 if orden == "nota-desc" else 10_001
        nota = Case(
            When(
                _CALIFICADA,
                then=Cast(
                    F("produccion__calificacion_promedio") * 1000, BigIntegerField()
                ),
            ),
            default=Value(sin_nota),
            output_field=BigIntegerField(),
        )
        return items.annotate(
            clave_nota=ExpressionWrapper(
                nota * 1_000_000_000 + F("id"), output_field=BigIntegerField()
            )
        )
    if orden == "titulo-asc":
        # Por el título que se ve: el traducido si existe, si no el canónico.
        # Sin acentos ni mayúsculas y con collation «C», para que el orden de la
        # base y la comparación del cursor sean el mismo.
        traduccion = ProduccionTraduccion.objects.filter(
            produccion=OuterRef("produccion"), idioma=idioma
        ).values("titulo")[:1]
        titulo = Coalesce(
            NullIf(Subquery(traduccion), Value("")), F("produccion__titulo")
        )
        return items.annotate(
            clave_titulo=Collate(
                Concat(
                    Lower(_Unaccent(titulo)),
                    Value(" "),
                    LPad(Cast("id", CharField()), 12, Value("0")),
                    output_field=CharField(),
                ),
                "C",
            )
        )
    return items


class ListaItemsView(TopesTMDBMixin, APIView):
    """Pagina o agrega producciones a una lista propia."""

    # Límite común de escrituras (26/10/2026); las lecturas no cuentan.
    throttle_classes: ClassVar[list] = [EscrituraThrottle]

    pagination_class = ListaItemCursorPagination

    def get(self, request, lista_id):
        lista = _lista_propia(request, lista_id)
        query = ListaItemsQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        datos = query.validated_data
        idioma = idioma_efectivo(request)
        items = _filtrar_items(
            Tiene.objects.filter(lista=lista)
            .select_related("produccion")
            .prefetch_related("produccion__traducciones"),
            datos,
        )
        paginator = self.pagination_class()
        paginator.ordering = _ORDENES_ITEMS[datos["orden"]]
        items = _anotar_clave_orden(items, datos["orden"], idioma)
        pagina = paginator.paginate_queryset(items, request, view=self)
        return paginator.get_paginated_response(
            ListaItemSerializer(
                pagina, many=True, context={"idioma": idioma_efectivo(request)}
            ).data
        )

    def post(self, request, lista_id):
        lista = _lista_propia(request, lista_id)
        serializer = AgregarItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        id_tmdb = serializer.validated_data["id_tmdb"]
        tipo = serializer.validated_data["tipo"]
        con_techo = lista.tipo == TipoLista.PERSONALIZADA
        # Antes de materializar, para no gastar llamadas a TMDB. Un título que
        # ya está es un duplicado aunque la lista esté llena (PR-Agent, #135):
        # un doble clic no tiene que decir «la lista está llena».
        if con_techo and lista.items.count() >= MAX_ITEMS_POR_LISTA:
            if lista.items.filter(
                produccion__id_tmdb=id_tmdb, produccion__tipo=tmdb_a_dominio(tipo)
            ).exists():
                raise ItemDuplicado
            raise _techo_de_items()
        produccion = materializar(id_tmdb, tipo)
        try:
            with transaction.atomic():
                if lista.tipo == TipoLista.PREDETERMINADA and (
                    lista.clave in CLAVES_DE_ESTADO
                ):
                    # Pendientes, Viendo y Vistas son estados de un título: entrar
                    # a una lo saca de las otras dos (PR 4). Es la misma función
                    # que usa el endpoint de estado.
                    anterior, item = poner_estado(request.user, produccion, lista.clave)
                    if anterior == lista.clave:
                        raise ItemDuplicado
                else:
                    if con_techo:
                        # Se vuelve a contar con la lista bloqueada: dos altas en
                        # paralelo con 999 ítems pasaban las dos el chequeo de arriba.
                        Lista.objects.select_for_update().get(pk=lista.pk)
                        if lista.items.count() >= MAX_ITEMS_POR_LISTA:
                            raise _techo_de_items()
                    item = Tiene.objects.create(lista=lista, produccion=produccion)
        except IntegrityError:
            raise ItemDuplicado from None
        return Response(
            ListaItemSerializer(
                item, context={"idioma": idioma_efectivo(request)}
            ).data,
            status=status.HTTP_201_CREATED,
        )


class ListaItemDetailView(APIView):
    """Quita un ítem de una lista propia."""

    # Límite común de escrituras (26/10/2026); las lecturas no cuentan.
    throttle_classes: ClassVar[list] = [EscrituraThrottle]

    def delete(self, request, lista_id, item_id):
        """Quita el ítem de la lista; la calificación, si la hay, no se toca.

        Hasta el PR 4, quitar de «Vistas» algo calificado era un 409 (Conflict)
        `rating_blocks_removal_from_watched` y había un flag
        `?borrar_calificacion=true`. Se retiraron los dos: el estado cambia
        libremente y la nota se conserva. Lo que sigue valiendo es lo inverso:
        borrar la nota saca de «Vistas» (`DELETE /api/reviews/{id}/`).
        """
        lista = _lista_propia(request, lista_id)
        item = get_object_or_404(Tiene, pk=item_id, lista=lista)
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _numero_de_pagina(valor):
    """El `?pagina=` como entero >= 1 (por defecto 1), o 400 `invalid`.

    Cero, negativos, decimales y texto dan el mismo error: la pregunta es una
    sola («¿es un entero positivo?»), así que el código también.
    """
    if valor is None:
        return 1
    try:
        numero = int(valor)
    except ValueError:
        numero = 0
    if numero < 1:
        raise ErrorValidacion(
            {"pagina": "Must be an integer greater than or equal to 1."},
            "invalid",
            parametros_por_ruta={("pagina",): {"expectedType": "integer"}},
        )
    return numero


# Cuántos de los títulos agregados más recientemente a «Vistas» son semillas de
# sus sugerencias (el vector y la firma de la caché). Ver `docs/decisiones.md`.
MAXIMO_SEMILLAS_VISTAS = 20

# Las sugerencias de una lista se muestran de a 12 y «Show more suggestions»
# reemplaza la tanda entera. El pool de 60 da 5 tandas: la inicial y 4
# renovaciones como mucho (issue #255). La ficha sigue cortando de a 10.
TAMANO_TANDA = 12


class ListaSugerenciasView(TopesTMDBMixin, APIView):
    """«Sugeridas para esta lista»: títulos parecidos a los de una lista propia.

    `GET /api/lists/{id}/suggestions/?pagina=N` responde
    `{results, pagina, paginas, nombre_usado}`; queda una página más mientras
    `pagina < paginas`. Tienen sugerencias las listas personalizadas, Favoritos
    y Vistas. Pendientes y Viendo dan 404 (Not Found), como si el recurso no
    existiera: son lo que la persona ya eligió ver o está viendo.

    Cómo se arma (`openspec/specs/similar-titles/`), en tres pasos:

    1. Las semillas son los títulos de la lista (de «Vistas», solo los últimos
       `MAXIMO_SEMILLAS_VISTAS`); el nombre se suma si «dice algo».
    2. El pool (hasta 60 títulos) sale de la caché, o se arma y se guarda bajo
       una *firma* de la lista: agregar, quitar o renombrar cambia la firma, y
       el pool viejo se vence solo. No hace falta código que invalide nada.
    3. A la página pedida se le sacan las «Vistas» del usuario DESPUÉS de leer
       la caché: el pool no lleva nada de nadie, y calificar un título (que lo
       agrega a «Vistas») no obliga a recalcularlo.
    """

    # Es una lectura: `EscrituraThrottle` solo cuenta escrituras, así que se usa
    # el límite del catálogo, como la ficha.
    throttle_classes: ClassVar[list] = [ScopedRateThrottle]
    throttle_scope = "catalogo"

    def get(self, request, lista_id):
        inicio = time.perf_counter()
        lista = _lista_propia(request, lista_id)
        if lista.tipo == TipoLista.PREDETERMINADA and lista.clave in (
            ClaveLista.PENDIENTES,
            ClaveLista.VIENDO,
        ):
            raise Http404
        pagina = _numero_de_pagina(request.query_params.get("pagina"))
        idioma = idioma_efectivo(request)

        # Del más nuevo al más viejo: los 3 primeros son las semillas de TMDB.
        items = list(
            Tiene.objects.filter(lista=lista)
            .order_by("-fecha_agregado", "-id")
            .values_list("produccion_id", "produccion__id_tmdb", "produccion__tipo")
        )
        if not items:
            return Response(
                {"results": [], "pagina": pagina, "paginas": 0, "nombre_usado": False}
            )
        if lista.tipo == TipoLista.PREDETERMINADA and lista.clave == ClaveLista.VISTAS:
            # «Vistas» crece sin techo (se llena sola al calificar). Con todos
            # sus títulos el centroide se diluye y la firma de la caché cambiaría
            # con casi cada calificación. Lo ya visto igual no se sugiere:
            # `vistos()` lo saca al armar cada página.
            items = items[:MAXIMO_SEMILLAS_VISTAS]

        ids = [pk for pk, _, _ in items]
        # Una lista de una sola clase pide solo esa clase (D-3); una mixta, ambas.
        tipos = {tipo for _, _, tipo in items}
        # Favoritos y Vistas tienen un nombre de sistema que no dice nada de la lista.
        nombre = lista.nombre if lista.tipo == TipoLista.PERSONALIZADA else ""
        usa_nombre = bool(nombre) and similares.nombre_dice_algo(nombre)
        clave = self._clave(lista, idioma, nombre, ids)

        pool, en_cache = similares.pool_en_cache(
            clave,
            lambda: self._armar(request, items, tipos, nombre, usa_nombre, clave),
            ttl=lambda pool: (
                similares.TTL_POOL if pool.completo else similares.TTL_POOL_INCOMPLETO
            ),
        )

        excluir = vistos(request.user)
        resultados = similares.pagina(
            pool,
            excluir_pares=excluir,
            numero=pagina,
            tamano=TAMANO_TANDA,
            idioma=idioma,
        )
        similares.materializar_mostradas(resultados)
        logger.info(
            "sugerencias: lista=%s semillas=%d cercanos=%d tmdb=%d nombre=%s "
            "cache=%s resultados=%d ms=%d",
            lista.pk,
            pool.semillas_con_vector,
            pool.cercanos,
            pool.de_tmdb,
            pool.nombre_usado,
            en_cache,
            len(resultados),
            (time.perf_counter() - inicio) * 1000,
        )
        return Response(
            {
                "results": resultados,
                "pagina": pagina,
                "paginas": similares.cantidad_de_paginas(
                    pool, excluir_pares=excluir, tamano=TAMANO_TANDA
                ),
                "nombre_usado": pool.nombre_usado,
            }
        )

    @staticmethod
    def _clave(lista, idioma, nombre, ids):
        """`similares:lista:{id}:{firma}` (ver `openspec/specs/similar-titles/`).

        La firma resume todo lo que cambia el pool: el modelo, el idioma, el
        nombre normalizado y los títulos de la lista (ordenados, para que el
        orden en que se agregaron no importe). «Vistas» NO entra.
        """
        partes = [
            MODEL_VERSION,
            idioma,
            similares.normalizar_nombre(nombre),
            ",".join(str(pk) for pk in sorted(ids)),
        ]
        # `\x1f` (separador de unidades) no aparece en ninguna de las partes:
        # así dos listas distintas no pueden dar el mismo texto al unirlas.
        firma = hashlib.sha256("\x1f".join(partes).encode()).hexdigest()
        return f"similares:lista:{lista.pk}:{firma}"

    @staticmethod
    def _armar(request, items, tipos, nombre, usa_nombre, clave):
        """Arma el pool; solo corre cuando la caché no lo tiene."""
        vector_nombre = similares.vector_del_nombre(nombre) if usa_nombre else None
        return similares.armar_pool(
            [pk for pk, _, _ in items],
            semillas_tmdb=[
                (id_tmdb, TIPO_TMDB[tipo]) for _, id_tmdb, tipo in items[:3]
            ],
            servicio=servicio_localizado(idioma_tmdb(request), get_catalog_service),
            semilla_azar=clave,
            tipos=sorted(tipos),
            vector_nombre=vector_nombre,
            nombre_omitido=usa_nombre and vector_nombre is None,
        )
