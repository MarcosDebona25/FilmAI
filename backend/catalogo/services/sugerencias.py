"""Sugerencias de la navbar (13/11/2026): títulos y personas con una sola llamada.

`GET /api/catalogo/suggest/?q=` usa `search/multi` de TMDB, que busca
películas, series y personas a la vez. El diseño está en
`openspec/specs/navbar-search/spec.md` y `docs/decisiones.md` (13/11/2026).

Los títulos conservan el orden de TMDB (la relevancia por nombre ya pone a
«Dune» primero con «dune»), pero se limpia:

- Títulos: solo los que pasan el corte de relevancia de Buscar (`es_relevante`).
  Si ninguno pasa, los títulos como vienen, igual que en la grilla.
- Personas: solo de `Acting` o `Directing` y con popularidad 1 o más (saca a
  «Nolan Yee», 0,1). Como mucho 2, para que no tapen a los títulos. Entre
  ellas manda la trayectoria (`_trayectoria`, 15/12/2026): con «stallone»,
  TMDB ponía primero a Scarlet Rose Stallone (popularidad 25, 8 títulos) y
  después a Sylvester. Ocupan los mismos lugares que en el orden de TMDB.
- Como mucho 5 en total. Con `tipo="person"` (el campo «Persona» de los
  filtros), solo personas y hasta 5.
"""

import math

from catalogo.services.explore import es_relevante

MAX_SUGERENCIAS = 5
MAX_PERSONAS = 2
# Popularidad mínima de una persona (medido el 13/11/2026: «Nolan Yee» 0,1 y
# «Chihiro Yoshioka» 0,4 quedan afuera; «Nolan North», 2,2, entra).
MIN_POPULARIDAD_PERSONA = 1
# `known_for_department` de TMDB → el rol que se muestra y se manda a Buscar.
# Guion, producción y demás quedan afuera de la v1 (pregunta Q-3 de la propuesta).
ROLES = {"Acting": "actor", "Directing": "director"}

# Los campos de cada título que usa el frontend (`normalizeTitles`).
CAMPOS_PELICULA = ("title", "release_date")
CAMPOS_SERIE = ("name", "first_air_date")


def sugerir(servicio, q, tipo="all"):
    """Hasta 5 sugerencias para el texto `q`: títulos de TMDB y personas por trayectoria."""
    datos = servicio.search_multi(q, 1)
    resultados = datos.get("results") or []

    pares = _pares_de_personas(resultados)
    # `sorted` es estable también con `reverse=True`: en un empate (o sin
    # `known_for`) queda el orden de TMDB.
    por_trayectoria = [
        p for _, p in sorted(pares, key=lambda par: _trayectoria(par[0]), reverse=True)
    ]
    if tipo == "person":
        return {"results": por_trayectoria[:MAX_SUGERENCIAS]}

    # Los lugares de la lista son los de las 2 primeras personas de TMDB; quiénes
    # los ocupan lo decide la trayectoria.
    lugares = {p["id"] for _, p in pares[:MAX_PERSONAS]}
    personas = por_trayectoria[:MAX_PERSONAS]
    titulos = [item for item in resultados if item.get("media_type") in ("movie", "tv")]
    pasan = [item for item in titulos if es_relevante(item, q)]
    elegidos = _combinar(resultados, pasan or titulos, lugares, personas)
    elegidos = elegidos[:MAX_SUGERENCIAS]
    # El español completa los títulos vacíos con el inglés, solo de los que se
    # muestran (los servicios de inglés no tienen este método: no hace falta).
    completar = getattr(servicio, "completar_titulos", None)
    titulos_elegidos = [item for item in elegidos if item["media_type"] != "person"]
    if completar is not None:
        completar(titulos_elegidos, "search_multi", q, 1)
    return {
        "results": [
            item if item["media_type"] == "person" else _titulo(item)
            for item in elegidos
        ]
    }


def _persona(item):
    """La persona como la usa el frontend, o `None` si no se sugiere."""
    if item.get("media_type") != "person":
        return None
    rol = ROLES.get(item.get("known_for_department"))
    if rol is None or (item.get("popularity") or 0) < MIN_POPULARIDAD_PERSONA:
        return None
    return {
        "media_type": "person",
        "id": item["id"],
        "name": item.get("name") or "",
        "rol": rol,
        "gender": item.get("gender"),
        "profile_path": item.get("profile_path"),
    }


def _pares_de_personas(resultados):
    """(item de TMDB, persona ya armada) de cada persona sugerible, sin repetir.

    El item hace falta porque trae `known_for`, que la persona armada no lleva.
    Si TMDB repite a alguien, queda la primera vez: si no, ocuparía dos puestos
    y dejaría afuera a otra persona.
    """
    pares = []
    vistas = set()
    for item in resultados:
        persona = _persona(item)
        if persona is not None and persona["id"] not in vistas:
            vistas.add(persona["id"])
            pares.append((item, persona))
    return pares


def _es_numero(valor):
    """Un número de verdad: `True` es un `int` en Python, pero no un voto."""
    return isinstance(valor, int | float) and not isinstance(valor, bool)


def _trayectoria(item):
    """Popularidad de hoy por los votos de sus títulos conocidos (`known_for`).

    El producto pide las dos cosas: Sylvester Stallone (9,3 por 25 365) queda
    antes que Scarlet Rose Stallone (25 por 901), y alguien con mucha obra pero
    hoy olvidado no tapa a quien se busca ahora. Sin `known_for` da 0.

    Lo que no tiene la forma esperada (una lista de títulos con `vote_count`
    numérico) cuenta como 0: un dato raro de TMDB no puede tirar las
    sugerencias, que además quedan una hora en la caché.
    """
    conocidos = item.get("known_for")
    popularidad = item.get("popularity")
    if not isinstance(conocidos, list) or not _es_numero(popularidad):
        return 0
    votos = sum(
        titulo["vote_count"]
        for titulo in conocidos
        if isinstance(titulo, dict) and _es_numero(titulo.get("vote_count"))
    )
    try:
        puntaje = float(popularidad) * votos
    except OverflowError:
        return 0
    # NaN o infinito desordenarían el `sorted`.
    return puntaje if math.isfinite(puntaje) else 0


def _combinar(originales, titulos, lugares, personas):
    """Títulos y personas en el orden de TMDB.

    `lugares` son los ids de las 2 primeras personas de TMDB: sus puestos son
    los de las personas. `personas` son las que los ocupan, en orden: las 2 de
    más trayectoria entre todas, que pueden no ser las mismas (una tercera con
    más obra entra en el lugar de una de ellas).
    """
    por_clave = {(t["media_type"], t["id"]): t for t in titulos}
    lugares = set(lugares)
    siguientes = iter(personas)
    elegidos = []
    for item in originales:
        if item.get("media_type") == "person":
            # Cada puesto se usa una vez, aunque TMDB repita a la persona.
            if item.get("id") in lugares:
                lugares.discard(item.get("id"))
                elegidos.append(next(siguientes))
        elif (clave := (item.get("media_type"), item.get("id"))) in por_clave:
            elegidos.append(por_clave[clave])
    return elegidos


def _titulo(item):
    """Solo los campos de TMDB que el frontend usa para dibujar la sugerencia."""
    fecha = CAMPOS_PELICULA if item["media_type"] == "movie" else CAMPOS_SERIE
    campos = ("media_type", "id", *fecha, "poster_path", "vote_average")
    salida = {campo: item.get(campo) for campo in campos}
    if item.get("campos_en_ingles"):
        salida["campos_en_ingles"] = item["campos_en_ingles"]
    return salida
