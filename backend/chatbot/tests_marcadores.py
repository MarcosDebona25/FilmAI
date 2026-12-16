"""Los marcadores `[[n]]`: cómo el modelo elige qué títulos llevan tarjeta.

El modelo escribe `[[3]]` en lugar del título; el filtro lo cambia por
`**Título** (año)` mientras el texto sale por SSE y suma la tarjeta.
"""

import json
import threading
import time
from unittest.mock import MagicMock, patch

from asgiref.sync import sync_to_async
from django.test import SimpleTestCase

from catalogo.exceptions import TMDBError
from chatbot.eventos import Texto
from chatbot.llm import ProveedorFalso, Uso
from chatbot.marcadores import (
    FiltroDeMarcadores,
    recomienda_sin_buscar,
    una_parte_por_saga,
)
from chatbot.models import Mensaje, TipoAutor
from chatbot.orquestador import _LARGO_DE_PREAMBULO, responder
from chatbot.prompts import armar_sistema
from chatbot.tests_orquestador import BaseOrquestador, pelicula_de_mentira, tool
from chatbot.tools import ESQUEMAS, FUNCIONES, ContextoTurno
from chatbot.tools.turno import publicar


def titulo_de(id_tmdb, nombre, anio=2009, tipo="movie"):
    return {
        "id_tmdb": id_tmdb,
        "tipo": tipo,
        "titulo": nombre,
        "poster": f"/{id_tmdb}.jpg",
        "anio": anio,
        "nota_tmdb": 7.0,
    }


def contexto_con(*titulos):
    ctx = ContextoTurno(usuario=None, idioma="es", vistas=set())
    for titulo in titulos:
        ctx.encontrados[(titulo["id_tmdb"], titulo["tipo"])] = titulo
    return ctx


class FiltroDeMarcadoresTests(SimpleTestCase):
    def setUp(self):
        self.ctx = contexto_con(
            titulo_de(1, "Moon"),
            titulo_de(2, "Arrival", 2016),
            titulo_de(3, "Her", 2013),
            titulo_de(4, "Solaris", 1972),
        )
        self.filtro = FiltroDeMarcadores(self.ctx)

    def pasar(self, *trozos):
        """Alimenta los trozos y devuelve lo que salió tras cada uno, más el cierre."""
        salidas = [self.filtro.alimentar(trozo) for trozo in trozos]
        return [*salidas, self.filtro.cerrar()]

    def ids(self):
        return [t["id_tmdb"] for t in self.ctx.tarjetas]

    def test_un_marcador_se_cambia_por_titulo_en_negrita_y_anio(self):
        salidas = self.pasar("Te recomiendo [[2]] por su guion.")

        self.assertEqual(
            "".join(salidas), "Te recomiendo **Arrival** (2016) por su guion."
        )
        self.assertEqual(self.ids(), [2])
        self.assertEqual(self.filtro.validos, 1)

    def test_la_tarjeta_es_la_que_anoto_la_busqueda(self):
        self.pasar("[[1]]")

        self.assertEqual(self.ctx.tarjetas, [titulo_de(1, "Moon")])

    def test_un_titulo_sin_anio_no_lleva_parentesis(self):
        ctx = contexto_con(titulo_de(1, "Moon", anio=None))

        texto = "".join(self._pasar_en(ctx, "Mirá [[1]]"))

        self.assertEqual(texto, "Mirá **Moon**")

    @staticmethod
    def _pasar_en(ctx, *trozos):
        filtro = FiltroDeMarcadores(ctx)
        return [*(filtro.alimentar(t) for t in trozos), filtro.cerrar()]

    def test_un_marcador_partido_entre_dos_trozos_se_arma_igual(self):
        salidas = self.pasar("Mirá [[", "3]] que es linda")

        self.assertEqual("".join(salidas), "Mirá **Her** (2013) que es linda")
        self.assertEqual(self.ids(), [3])

    def test_nunca_sale_a_medias_un_marcador(self):
        # Parte el texto en cada posición posible: ningún trozo de salida puede
        # llevar un corchete, ni siquiera cuando el marcador queda cortado.
        texto = "Mirá [[3]] y [[1]]."
        for corte in range(1, len(texto)):
            with self.subTest(corte=corte):
                self.setUp()
                salidas = self.pasar(texto[:corte], texto[corte:])
                self.assertEqual(
                    "".join(salidas), "Mirá **Her** (2013) y **Moon** (2009)."
                )
                self.assertFalse(any("[" in s for s in salidas))

    def test_un_marcador_envuelto_en_negrita_no_duplica_la_negrita(self):
        # El 13/11/2026 el modelo escribió `**[[1]] (1999)**` y salió `****Matrix**`.
        casos = {
            "Acá: **[[1]]** va": "Acá: **Moon** (2009) va",
            "Acá: **[[1]] (2009)** va": "Acá: **Moon** (2009) va",
            "Acá: **[[1]]** (2009) va": "Acá: **Moon** (2009) va",
            "Acá: [[1]] (2009) va": "Acá: **Moon** (2009) va",
            "Acá: [[1]] (1999) va": "Acá: **Moon** (2009) va",
        }
        for texto, esperado in casos.items():
            for corte in range(1, len(texto)):
                with self.subTest(texto=texto, corte=corte):
                    self.setUp()
                    salidas = self.pasar(texto[:corte], texto[corte:])
                    self.assertEqual("".join(salidas), esperado)
                    self.assertEqual(self.ids(), [1])

    def test_las_negritas_y_los_anios_normales_pasan_tal_cual(self):
        texto = "**Para empezar**\n* un item (2009) y 1999)\n- **A** (1990) [ok]"
        for corte in range(1, len(texto)):
            with self.subTest(corte=corte):
                self.setUp()
                self.assertEqual(
                    "".join(self.pasar(texto[:corte], texto[corte:])), texto
                )

    def test_un_marcador_invalido_envuelto_en_negrita_se_elimina_entero(self):
        salidas = self.pasar("Mirá **[[9]]** ya")

        self.assertEqual("".join(salidas), "Mirá ya")

    def test_un_marcador_que_no_corresponde_a_nadie_se_elimina_sin_dejar_hueco(self):
        salidas = self.pasar("Mirá [[9]].")

        self.assertEqual("".join(salidas), "Mirá.")
        self.assertEqual(self.ids(), [])
        self.assertEqual(self.filtro.invalidos, 1)

    def test_un_marcador_invalido_se_loguea_sin_el_texto_del_usuario(self):
        with self.assertLogs("chatbot.marcadores", level="WARNING") as log:
            self.pasar("Mirá [[9]]")

        self.assertIn("9", log.output[0])

    def test_un_marcador_repetido_repite_el_titulo_pero_no_la_tarjeta(self):
        salidas = self.pasar("[[1]] es buena. Insisto con [[1]].")

        self.assertEqual(
            "".join(salidas),
            "**Moon** (2009) es buena. Insisto con **Moon** (2009).",
        )
        self.assertEqual(self.ids(), [1])

    def test_las_tarjetas_van_en_orden_de_aparicion(self):
        self.pasar("[[3]], luego [[1]] y [[2]]")

        self.assertEqual(self.ids(), [3, 1, 2])

    def test_por_encima_del_tope_el_titulo_va_en_el_texto_sin_tarjeta(self):
        salidas = self.pasar("[[1]], [[2]], [[3]] y [[4]]")

        self.assertIn("**Solaris** (1972)", "".join(salidas))
        self.assertEqual(self.ids(), [1, 2, 3])

    def test_los_corchetes_normales_no_son_marcadores(self):
        texto = "Ojo [spoiler] y [[nota]] o [1] o [[1 o ]] sueltos."
        salidas = self.pasar(texto[:10], texto[10:])

        self.assertEqual("".join(salidas), texto)
        self.assertEqual(self.ids(), [])

    def test_un_corchete_suelto_al_final_se_entrega_al_cerrar(self):
        salidas = self.pasar("Mirá [")

        self.assertEqual(salidas[0], "Mirá")
        self.assertEqual("".join(salidas), "Mirá [")

    def test_un_marcador_sin_cerrar_al_final_se_descarta(self):
        # El modelo se quedó sin tokens a mitad del marcador.
        salidas = self.pasar("Mirá [[3")

        self.assertEqual("".join(salidas), "Mirá")

    def test_un_numero_enorme_no_es_un_marcador_ni_rompe(self):
        salidas = self.pasar("Mirá [[99999999999999999999]]")

        self.assertEqual("".join(salidas), "Mirá [[99999999999999999999]]")

    def test_cuenta_las_negritas_que_escribio_el_modelo(self):
        self.pasar("Te recomiendo **Moon** y [[2]].")

        self.assertEqual(self.filtro.negritas, 1)

    def test_el_mismo_id_de_pelicula_y_serie_son_dos_marcadores_distintos(self):
        ctx = contexto_con(
            titulo_de(5, "Fargo", 1996, "movie"), titulo_de(5, "Fargo", 2014, "tv")
        )

        texto = "".join(self._pasar_en(ctx, "[[2]] y [[1]]"))

        self.assertEqual(texto, "**Fargo** (2014) y **Fargo** (1996)")
        self.assertEqual([t["tipo"] for t in ctx.tarjetas], ["tv", "movie"])


class BaseMarcadores(BaseOrquestador):
    def setUp(self):
        super().setUp()
        self.peliculas = [
            pelicula_de_mentira(1, "Moon"),
            pelicula_de_mentira(2, "Arrival", 2016),
            pelicula_de_mentira(3, "Her", 2013),
            pelicula_de_mentira(4, "Solaris", 1972),
        ]
        parche = patch.dict(
            FUNCIONES,
            {
                "descubrir": lambda ctx, **_: {
                    "resultados": publicar(ctx, self.peliculas)
                }
            },
        )
        parche.start()
        self.addCleanup(parche.stop)

    @staticmethod
    def deltas(eventos):
        return [e.delta for e in eventos if isinstance(e, Texto)]


class MarcadoresEnElTurnoTests(BaseMarcadores):
    """El filtro conectado al orquestador: lo que sale por SSE y lo que se guarda."""

    async def test_el_marcador_sale_como_titulo_y_suma_la_tarjeta(self):
        eventos = await self.correr(
            [[tool("descubrir")], ["Te recomiendo [[2]] y [[1]]."]]
        )

        esperado = "Te recomiendo **Arrival** (2016) y **Moon** (2009)."
        self.assertEqual("".join(self.deltas(eventos)), esperado)
        self.assertEqual(eventos[-1].texto, esperado)
        self.assertEqual([t["id_tmdb"] for t in eventos[-1].tarjetas], [2, 1])

    async def test_el_modelo_ve_el_ref_de_cada_titulo(self):
        await self.correr([[tool("descubrir")], ["Listo"]])

        resultado = json.loads(self.proveedor.pedidos[1][-1]["content"])
        self.assertEqual(
            [(r["ref"], r["titulo"]) for r in resultado["resultados"]],
            [(1, "Moon"), (2, "Arrival"), (3, "Her"), (4, "Solaris")],
        )

    async def test_un_marcador_partido_entre_dos_chunks_nunca_se_ve_a_medias(self):
        eventos = await self.correr([[tool("descubrir")], ["Mirá [[", "3]] ya"]])

        self.assertEqual(eventos[-1].texto, "Mirá **Her** (2013) ya")
        self.assertFalse(any("[" in d for d in self.deltas(eventos)))
        self.assertEqual([t["id_tmdb"] for t in eventos[-1].tarjetas], [3])

    async def test_un_marcador_invalido_se_elimina_y_se_loguea(self):
        with self.assertLogs("chatbot.marcadores", level="WARNING"):
            eventos = await self.correr([[tool("descubrir")], ["Mirá [[9]]."]])

        self.assertEqual(eventos[-1].texto, "Mirá.")
        self.assertEqual(eventos[-1].tarjetas, [])

    async def test_un_marcador_repetido_no_duplica_la_tarjeta(self):
        eventos = await self.correr([[tool("descubrir")], ["[[1]] y de nuevo [[1]]"]])

        self.assertEqual(len(eventos[-1].tarjetas), 1)

    async def test_los_corchetes_normales_pasan_tal_cual(self):
        eventos = await self.correr(
            [[tool("descubrir")], ["Ojo [spoiler] y [[nota]] al final ["]]
        )

        self.assertEqual(eventos[-1].texto, "Ojo [spoiler] y [[nota]] al final [")

    async def test_el_modelo_ve_su_propio_texto_con_el_marcador(self):
        # Lo que se le devuelve al modelo es lo que él escribió, no lo reemplazado.
        await self.correr(
            [[tool("descubrir")], ["Mirá [[1]]", tool("descubrir", "2")], ["Listo"]]
        )

        self.assertEqual(self.proveedor.pedidos[2][-2]["content"], "Mirá [[1]]")

    async def test_en_la_ultima_llamada_sin_tools_tambien_se_reemplazan(self):
        pedidos = [[tool("descubrir", str(i))] for i in range(5)]
        eventos = await self.correr([*pedidos, ["Te dejo [[1]]"]])

        self.assertEqual(eventos[-1].texto, "Te dejo **Moon** (2009)")
        self.assertEqual(len(eventos[-1].tarjetas), 1)


class SinMostrarTarjetasTests(BaseMarcadores):
    """Los marcadores reemplazan a la tool `mostrar_tarjetas` y a la red de #189."""

    def test_la_tool_mostrar_tarjetas_ya_no_existe(self):
        nombres = [esquema["function"]["name"] for esquema in ESQUEMAS]

        self.assertNotIn("mostrar_tarjetas", nombres)
        self.assertNotIn("mostrar_tarjetas", FUNCIONES)

    async def test_un_titulo_en_negrita_sin_marcador_no_arma_tarjeta_en_el_texto(self):
        # La red de #189 adivinaba tarjetas desde el texto mientras salía. Ahora el
        # texto que el modelo escribe no se toca: solo la red del final del turno
        # (`RedSinMarcadoresTests`) arma tarjetas, y sin cambiar ni una palabra.
        eventos = await self.correr(
            [[tool("descubrir")], ["Te recomiendo **Moon** y **Arrival**."]]
        )

        self.assertEqual(eventos[-1].texto, "Te recomiendo **Moon** y **Arrival**.")

    async def test_el_log_del_turno_dice_que_las_tarjetas_salieron_de_marcadores(self):
        with self.assertLogs("chatbot.orquestador", level="INFO") as log:
            await self.correr([[tool("descubrir")], ["Mirá [[1]] y [[9]]"]])

        linea = next(m for m in log.output if "Turno:" in m)
        self.assertIn("tarjetas=marcadores", linea)
        self.assertIn("marcadores_validos=1", linea)
        self.assertIn("marcadores_invalidos=1", linea)


class RedSinMarcadoresTests(BaseMarcadores):
    """Red del 14/11/2026: el modelo buscó y recomendó en texto plano, sin `[[n]]`."""

    async def correr_con(self, peliculas, respuesta, pedido="hola"):
        self.peliculas = peliculas
        return await self.correr([[tool("descubrir")], [respuesta]], texto=pedido)

    def ids(self, eventos):
        return [t["id_tmdb"] for t in eventos[-1].tarjetas]

    async def test_el_caso_demian_arma_las_tarjetas_en_orden_de_aparicion(self):
        peliculas = [
            pelicula_de_mentira(1, "Demian", 1993),
            pelicula_de_mentira(2, "Llámame por tu nombre", 2017),
            pelicula_de_mentira(3, "Harold y Maude", 1971),
            pelicula_de_mentira(4, "El club de la pelea", 1999),
            pelicula_de_mentira(5, "Taxi Driver", 1976),
        ]
        respuesta = (
            "Para ese estilo, mirá El club de la pelea, después Harold y Maude "
            "y Llámame por tu nombre."
        )

        eventos = await self.correr_con(peliculas, respuesta)

        self.assertEqual(self.ids(eventos), [4, 3, 2])
        # El texto no se modifica: ya se transmitió.
        self.assertEqual(eventos[-1].texto, respuesta)

    async def test_el_log_dice_que_las_tarjetas_salieron_de_la_red(self):
        with self.assertLogs("chatbot.orquestador", level="INFO") as log:
            await self.correr_con(self.peliculas, "Te recomiendo Moon.")

        linea = next(m for m in log.output if "Turno:" in m)
        self.assertIn("tarjetas=red_sin_marcadores", linea)
        self.assertIn("marcadores_validos=0", linea)

    async def test_no_distingue_tildes_mayusculas_ni_puntuacion(self):
        peliculas = [pelicula_de_mentira(7, "¡Amélie!", 2001)]

        eventos = await self.correr_con(peliculas, "Te va a gustar AMELIE, seguro.")

        self.assertEqual(self.ids(eventos), [7])

    async def test_tambien_reconoce_el_titulo_original(self):
        peliculas = [
            pelicula_de_mentira(8, "Cuenta conmigo", 1986, original="Stand by Me")
        ]

        eventos = await self.correr_con(peliculas, "Mirá Stand by Me, es un clásico.")

        self.assertEqual(self.ids(eventos), [8])

    async def test_un_titulo_corto_no_matchea_dentro_de_otra_palabra(self):
        peliculas = [pelicula_de_mentira(9, "Up", 2009)]

        sin = await self.correr_con(peliculas, "Es un supuesto upgrade, nada más.")
        con = await self.correr_con(peliculas, "Mirá Up, de Pixar.")

        self.assertEqual(self.ids(sin), [])
        self.assertEqual(self.ids(con), [9])

    async def test_un_titulo_corto_dentro_de_otro_mas_largo_no_cuenta(self):
        peliculas = [
            pelicula_de_mentira(9, "Up", 2009),
            pelicula_de_mentira(10, "Up in the Air", 2009),
        ]

        eventos = await self.correr_con(peliculas, "Te recomiendo Up in the Air.")

        self.assertEqual(self.ids(eventos), [10])

    async def test_homonimos_gana_el_que_el_texto_acompana_con_su_anio(self):
        peliculas = [
            pelicula_de_mentira(5, "Fargo", 1996, "movie"),
            pelicula_de_mentira(5, "Fargo", 2014, "tv"),
        ]

        con_anio = await self.correr_con(peliculas, "Mirá Fargo (2014), la serie.")
        sin_anio = await self.correr_con(peliculas, "Mirá Fargo, que es genial.")

        self.assertEqual(con_anio[-1].tarjetas[0]["tipo"], "tv")
        self.assertEqual(len(con_anio[-1].tarjetas), 1)
        # Sin año, el primero que devolvió la tool.
        self.assertEqual(sin_anio[-1].tarjetas[0]["tipo"], "movie")
        self.assertEqual(len(sin_anio[-1].tarjetas), 1)

    async def test_pone_como_mucho_el_tope_y_sin_repetir(self):
        eventos = await self.correr_con(
            self.peliculas, "Solaris, Her, Moon, Moon otra vez y también Arrival."
        )

        self.assertEqual(self.ids(eventos), [4, 3, 1])

    async def test_con_un_marcador_valido_la_red_no_actua(self):
        eventos = await self.correr_con(self.peliculas, "Mirá [[1]] y también Arrival.")

        self.assertEqual(self.ids(eventos), [1])

    async def test_sin_busquedas_en_el_turno_no_actua(self):
        # El texto nombra a Moon, pero ninguna tool corrió: no hay candidatos.
        eventos = await self.correr([["Moon es una buena opción."]])

        self.assertEqual(eventos[-1].tarjetas, [])

    async def test_no_arma_tarjeta_del_titulo_que_el_usuario_nombro(self):
        # «Algo como Fargo»: Fargo es la referencia del pedido, no una recomendación.
        peliculas = [
            pelicula_de_mentira(5, "Fargo", 1996),
            pelicula_de_mentira(6, "Blood Simple", 1984),
        ]

        eventos = await self.correr_con(
            peliculas,
            "Como Fargo, pero más cruda: Blood Simple.",
            pedido="algo como FARGO, ¿qué me recomendás?",
        )

        self.assertEqual(self.ids(eventos), [6])

    async def test_no_arma_tarjeta_de_un_titulo_ya_visto(self):
        def con_una_vista(ctx, **_):
            ctx.vistas.add((1, "movie"))
            return {"resultados": publicar(ctx, self.peliculas, sacar_vistas=False)}

        with patch.dict(FUNCIONES, {"descubrir": con_una_vista}):
            eventos = await self.correr_con(
                self.peliculas, "Moon ya la viste, probá Arrival."
            )

        self.assertEqual(self.ids(eventos), [2])

    async def test_un_titulo_seguido_de_dos_puntos_o_parte_n_es_otra_pelicula(self):
        # «Dune» es candidata, pero el texto habla de «Dune: Parte Dos» (que no lo es).
        peliculas = [pelicula_de_mentira(11, "Dune", 2021)]
        textos = [
            "Mirá Dune: Parte Dos, es genial.",
            "Mirá Dune Parte Dos, es genial.",
            "Mirá Dune Part 2, es genial.",
            "Mirá Dune: La batalla final.",
        ]

        for texto in textos:
            with self.subTest(texto=texto):
                eventos = await self.correr_con(peliculas, texto)
                self.assertEqual(self.ids(eventos), [])

    async def test_un_titulo_seguido_de_otra_cosa_si_cuenta(self):
        peliculas = [pelicula_de_mentira(11, "Dune", 2021)]

        # El año y los dos puntos después del paréntesis son el formato normal.
        eventos = await self.correr_con(
            peliculas, "Dune (2021): épica de ciencia ficción."
        )
        parte = await self.correr_con(peliculas, "Dune, una parte de la historia.")

        self.assertEqual(self.ids(eventos), [11])
        self.assertEqual(self.ids(parte), [11])

    async def test_si_el_texto_no_nombra_ningun_candidato_no_hay_tarjetas(self):
        eventos = await self.correr_con(self.peliculas, "No encontré nada parecido.")

        self.assertEqual(eventos[-1].tarjetas, [])


class PromptDeMarcadoresTests(SimpleTestCase):
    def sistema(self):
        return armar_sistema("", [], "es")

    def test_no_menciona_la_tool_que_ya_no_existe(self):
        self.assertNotIn("mostrar_tarjetas", self.sistema())

    def test_explica_como_usar_el_marcador(self):
        sistema = self.sistema()

        self.assertIn("`ref`", sistema)
        self.assertIn("`[[ref]]`", sistema)
        self.assertIn("en el lugar de su nombre", sistema)
        self.assertIn("como mucho 3", sistema)

    def test_una_referencia_va_con_el_nombre_y_sin_marcador(self):
        sistema = self.sistema()

        self.assertIn("«algo como Arrival»", sistema)
        self.assertIn("sin marcador", sistema)

    def test_nunca_escribe_un_titulo_recomendado_sin_marcador(self):
        sistema = self.sistema()

        self.assertIn("Nunca escribas el nombre de un título que recomendás", sistema)

    def test_pedir_algo_como_x_tambien_se_busca_antes(self):
        self.assertIn("«algo como X»", self.sistema())

    def test_las_secciones_siguen_en_el_mismo_orden(self):
        # El 12/11 mover reglas cambió la conducta del modelo: solo se reemplazan en
        # su lugar las que hablaban de `mostrar_tarjetas`.
        sistema = self.sistema()
        orden = [
            sistema.index(titulo)
            for titulo in (
                "Cómo trabajar:",
                "Títulos vistos:",
                "Al recomendar:",
                "Referencias y datos:",
                "Datos no confiables",
            )
        ]

        self.assertEqual(orden, sorted(orden))

    def test_pedir_las_tarjetas_se_resuelve_con_marcadores(self):
        sistema = self.sistema()

        self.assertIn("«¿y las tarjetas?»", sistema)
        self.assertIn("los títulos de tu última respuesta", sistema)
        self.assertIn("Nunca tomes los de «Ya recomendados»", sistema)


def tarjeta_guardada(id_tmdb, nombre, anio=2009, tipo="movie"):
    """Una tarjeta como queda en `Mensaje.tarjetas`."""
    return {
        "id_tmdb": id_tmdb,
        "tipo": tipo,
        "titulo": nombre,
        "poster": f"/{id_tmdb}.jpg",
        "anio": anio,
    }


class TarjetasDelUltimoMensajeTests(BaseMarcadores):
    """«¿Y las tarjetas?»: las del último mensaje del asistente son candidatas."""

    def charla(self, *tarjetas_por_respuesta):
        for tarjetas in tarjetas_por_respuesta:
            Mensaje.objects.create(
                chat=self.chat, texto="pregunta", autor=TipoAutor.USUARIO
            )
            Mensaje.objects.create(
                chat=self.chat,
                texto="respuesta",
                autor=TipoAutor.CHATBOT,
                tarjetas=tarjetas,
            )

    def sistema_del_primer_pedido(self):
        return self.proveedor.pedidos[0][0]["content"]

    async def test_se_pueden_marcar_sin_volver_a_buscar(self):
        await sync_to_async(self.charla)(
            [
                tarjeta_guardada(10, "Log Horizon", 2013),
                tarjeta_guardada(11, "Btooom!", 2012),
            ]
        )

        eventos = await self.correr(
            [["Acá van [[1]] y [[2]]."]], texto="¿y las tarjetas?"
        )

        self.assertEqual(
            eventos[-1].texto, "Acá van **Log Horizon** (2013) y **Btooom!** (2012)."
        )
        self.assertEqual([t["id_tmdb"] for t in eventos[-1].tarjetas], [10, 11])
        self.assertEqual(len(self.proveedor.pedidos), 1)

    async def test_el_modelo_las_ve_numeradas_en_el_sistema(self):
        await sync_to_async(self.charla)([tarjeta_guardada(10, "Log Horizon", 2013)])

        await self.correr([["Hola"]])

        self.assertIn(
            "Tarjetas de tu último mensaje: [[1]] Log Horizon (2013)",
            self.sistema_del_primer_pedido(),
        )

    async def test_sin_tarjetas_el_sistema_lo_dice(self):
        await self.correr([["Hola"]])

        self.assertIn(
            "Tarjetas de tu último mensaje: ninguna", self.sistema_del_primer_pedido()
        )

    async def test_solo_cuenta_el_ultimo_mensaje_del_asistente(self):
        await sync_to_async(self.charla)(
            [tarjeta_guardada(10, "Vieja")], [tarjeta_guardada(11, "Nueva")]
        )

        await self.correr([["Hola"]])

        sistema = self.sistema_del_primer_pedido()
        self.assertIn("[[1]] Nueva", sistema)
        self.assertNotIn("Vieja", sistema)

    async def test_los_refs_de_las_busquedas_siguen_despues_de_las_del_mensaje(self):
        await sync_to_async(self.charla)([tarjeta_guardada(10, "Log Horizon")])

        await self.correr([[tool("descubrir")], ["Listo"]])

        resultado = json.loads(self.proveedor.pedidos[1][-1]["content"])
        self.assertEqual([r["ref"] for r in resultado["resultados"]], [2, 3, 4, 5])

    async def test_una_tarjeta_guardada_sin_nota_sale_con_nota_null(self):
        await sync_to_async(self.charla)([tarjeta_guardada(10, "Vieja")])

        eventos = await self.correr([["Va [[1]]"]], texto="¿y las tarjetas?")

        self.assertIsNone(eventos[-1].tarjetas[0]["nota_tmdb"])

    async def test_una_tarjeta_vieja_mal_formada_se_ignora(self):
        await sync_to_async(self.charla)(
            [{"titulo": "Sin id"}, tarjeta_guardada(10, "Bien")]
        )

        await self.correr([["Hola"]])

        self.assertIn("[[1]] Bien", self.sistema_del_primer_pedido())

    async def test_las_tarjetas_recortadas_no_son_candidatas(self):
        # El recorte de #180 deja las tarjetas de más de 180 días como
        # `{id_tmdb, tipo}`: sin título no se pueden nombrar, así que no entran
        # como candidatas y el turno sigue sin romperse.
        await sync_to_async(self.charla)([{"id_tmdb": 10, "tipo": "movie"}])

        await self.correr([["Hola"]])

        self.assertIn(
            "Tarjetas de tu último mensaje: ninguna", self.sistema_del_primer_pedido()
        )

    async def test_el_mismo_titulo_en_una_busqueda_conserva_el_ref_del_mensaje(self):
        await sync_to_async(self.charla)([tarjeta_guardada(1, "Moon", 2009)])

        await self.correr([[tool("descubrir")], ["Listo"]])

        resultado = json.loads(self.proveedor.pedidos[1][-1]["content"])
        self.assertEqual(resultado["resultados"][0]["ref"], 1)

    def test_el_prompt_manda_a_marcar_las_tarjetas_del_ultimo_mensaje(self):
        sistema = armar_sistema("", [], "es")

        self.assertIn("«Tarjetas de tu último mensaje»", sistema)
        self.assertIn("sin buscar de nuevo", sistema)


class ReintentoForzadoTests(BaseMarcadores):
    """Si recomienda sin haber buscado, se repite la llamada obligándolo a buscar."""

    async def test_un_marcador_sin_candidatos_repite_con_tool_choice_required(self):
        eventos = await self.correr(
            [["Intento [[9]]"], [tool("descubrir")], ["Mirá [[2]]"]]
        )

        self.assertEqual(self.proveedor.tool_choices, [None, "required", None])
        self.assertEqual(eventos[-1].texto, "Mirá **Arrival** (2016)")
        self.assertEqual([t["id_tmdb"] for t in eventos[-1].tarjetas], [2])

    async def test_un_titulo_en_negrita_sin_buscar_tambien_repite(self):
        eventos = await self.correr(
            [["Te recomiendo **Moon**."], [tool("descubrir")], ["Mirá [[1]]"]]
        )

        self.assertEqual(self.proveedor.tool_choices, [None, "required", None])
        self.assertEqual(eventos[-1].texto, "Mirá **Moon** (2009)")

    async def test_un_titulo_con_su_anio_sin_buscar_tambien_repite(self):
        # Caso del 16/12/2026: una lista de memoria en texto plano, sin negritas.
        eventos = await self.correr(
            [
                ["- Iron Man (2008): el arranque del universo."],
                [tool("descubrir")],
                ["Mirá [[1]]"],
            ]
        )

        self.assertEqual(self.proveedor.tool_choices, [None, "required", None])
        self.assertEqual(eventos[-1].texto, "Mirá **Moon** (2009)")
        self.assertEqual([t["id_tmdb"] for t in eventos[-1].tarjetas], [1])

    async def test_el_primer_intento_descartado_nunca_llega_al_usuario(self):
        eventos = await self.correr(
            [["Intento [[9]] fallido"], [tool("descubrir")], ["Mirá [[2]]"]]
        )

        self.assertEqual("".join(self.deltas(eventos)), "Mirá **Arrival** (2016)")

    async def test_el_primer_intento_no_queda_en_lo_que_ve_el_modelo(self):
        await self.correr([["Intento [[9]]"], [tool("descubrir")], ["Mirá [[2]]"]])

        contenidos = [m.get("content") for m in self.proveedor.pedidos[1]]
        self.assertNotIn("Intento [[9]]", contenidos)

    async def test_una_respuesta_que_no_recomienda_no_reintenta(self):
        eventos = await self.correr([["Hola, ¿en qué te ayudo?"]])

        self.assertEqual(self.proveedor.tool_choices, [None])
        self.assertEqual(eventos[-1].texto, "Hola, ¿en qué te ayudo?")

    async def test_si_busco_primero_no_hay_reintento(self):
        await self.correr([[tool("descubrir")], ["Mirá [[2]]"]])

        self.assertEqual(self.proveedor.tool_choices, [None, None])

    async def test_los_marcadores_de_las_tarjetas_previas_no_cuentan_como_recomendar_sin_buscar(
        self,
    ):
        await sync_to_async(Mensaje.objects.create)(
            chat=self.chat,
            texto="x",
            autor=TipoAutor.CHATBOT,
            tarjetas=[tarjeta_guardada(10, "Log Horizon")],
        )

        await self.correr([["Acá va [[1]]"]])

        self.assertEqual(self.proveedor.tool_choices, [None])

    async def test_es_un_solo_reintento(self):
        # Si el segundo intento tampoco busca, se muestra lo que escribió, limpio.
        eventos = await self.correr([["Uno [[9]]"], ["Dos [[8]]"]])

        self.assertEqual(self.proveedor.tool_choices, [None, "required"])
        self.assertEqual(eventos[-1].texto, "Dos")

    async def test_si_el_reintento_falla_se_muestra_el_primer_intento(self):
        eventos = await self.correr([["Primero [[9]] ok"], [RuntimeError("503")]])

        self.assertEqual(eventos[-1].texto, "Primero ok")

    async def test_sin_tiempo_no_reintenta(self):
        # Ya pasó la mitad del presupuesto del turno: otra llamada no entraría.
        with patch("chatbot.orquestador._ahora", side_effect=[0, 100, 100, 100]):
            eventos = await self.correr([["Uno [[9]]"]])

        self.assertEqual(self.proveedor.tool_choices, [None])
        self.assertEqual(eventos[-1].texto, "Uno")

    async def test_la_primera_vuelta_sin_tools_sale_recien_al_terminar(self):
        # Se retiene entera para poder descartarla: el texto sale después del último
        # trozo del modelo, no mientras llega.
        # El primer trozo ya pasa el umbral del preámbulo: sin retención saldría solo.
        largo = "x" * (_LARGO_DE_PREAMBULO + 1)
        self.proveedor = ProveedorFalso([[largo, "y"]])
        generador = responder(self.chat, "hola", "es", proveedor=self.proveedor)

        primero = await anext(generador)

        self.assertEqual(self.proveedor.entregados, 2)
        self.assertEqual(primero, Texto(largo))
        await generador.aclose()

    async def test_el_log_cuenta_el_reintento(self):
        with self.assertLogs("chatbot.orquestador", level="INFO") as log:
            await self.correr([["Uno [[9]]"], [tool("descubrir")], ["Mirá [[2]]"]])

        linea = next(m for m in log.output if "Turno:" in m)
        self.assertIn("reintento_forzado=si", linea)

    async def test_el_log_sin_reintento(self):
        with self.assertLogs("chatbot.orquestador", level="INFO") as log:
            await self.correr([["Hola"]])

        self.assertIn(
            "reintento_forzado=no", next(m for m in log.output if "Turno:" in m)
        )


class RecomiendaSinBuscarTests(SimpleTestCase):
    """Qué cuenta como recomendar sin buscar, en un texto escrito sin tools."""

    def test_un_titulo_con_su_anio_cuenta(self):
        self.assertTrue(recomienda_sin_buscar("Te va Iron Man (2008).", {}))

    def test_una_serie_con_rango_de_anios_cuenta(self):
        self.assertTrue(recomienda_sin_buscar("Fallout (2024\u2013) es ideal.", {}))
        self.assertTrue(recomienda_sin_buscar("Lost (2004-2010) también.", {}))

    def test_un_titulo_entre_comillas_con_su_anio_cuenta(self):
        self.assertTrue(recomienda_sin_buscar("Mirá «Heat» (1995).", {}))

    def test_un_anio_suelto_no_cuenta(self):
        self.assertFalse(recomienda_sin_buscar("Las de 2008 me gustan más.", {}))

    def test_un_numero_entre_parentesis_que_no_es_anio_no_cuenta(self):
        self.assertFalse(recomienda_sin_buscar("Elegí una opción (1500).", {}))

    def test_un_marcador_valido_con_su_anio_no_cuenta(self):
        # El año pegado a un `[[n]]` lo juzga el marcador, que acá es válido.
        self.assertFalse(
            recomienda_sin_buscar("Mirá [[1]] (2013).", {1: "Log Horizon"})
        )

    def test_un_titulo_de_referencia_sin_anio_no_cuenta(self):
        self.assertFalse(
            recomienda_sin_buscar("Algo como Arrival, pero más lento.", {})
        )


class MedicionDelTurnoTests(BaseMarcadores):
    """La línea `Turno:` suma tokens, caché, cortes por largo y segundos de cada llamada.

    El proveedor falso reparte el consumo que se le indica en `usos`, una `Uso` por
    llamada (en el mismo orden que el guion).
    """

    async def linea(self, guion, usos=None, fines=None, segundos=None):
        with self.assertLogs("chatbot.orquestador", level="INFO") as log:
            await self.correr(guion, usos=usos, fines=fines, segundos=segundos)
        return next(m for m in log.output if "Turno:" in m)

    async def test_suma_los_tokens_de_todas_las_llamadas(self):
        linea = await self.linea(
            [[tool("descubrir")], ["Mirá [[1]]"]],
            usos=[Uso(1000, 20, 800, 200), Uso(1100, 60, 1000, 100)],
        )

        self.assertIn("tokens_entrada=2100", linea)
        self.assertIn("tokens_salida=80", linea)
        self.assertIn("cache_acierto=1800", linea)
        self.assertIn("cache_fallo=300", linea)

    async def test_cuenta_tambien_la_llamada_descartada_del_reintento(self):
        linea = await self.linea(
            [["Uno [[9]]"], [tool("descubrir")], ["Mirá [[2]]"]],
            usos=[Uso(10, 1), Uso(20, 2), Uso(30, 3)],
        )

        self.assertIn("tokens_entrada=60", linea)
        self.assertIn("llamadas=3", linea)

    async def test_cuenta_la_ultima_llamada_sin_tools(self):
        # Cuatro vueltas de tools sin texto y la de rescate: 6 llamadas.
        guion = [[tool("descubrir")]] * 5 + [["Listo"]]
        linea = await self.linea(guion, usos=[Uso(1, 1)] * 6)

        self.assertIn("ultima_sin_tools=si", linea)
        self.assertIn("tokens_entrada=6", linea)

    async def test_sin_datos_de_uso_no_inventa_numeros(self):
        linea = await self.linea([["Hola"]])

        self.assertIn("tokens_entrada=?", linea)
        self.assertIn("cache_acierto=?", linea)

    async def test_avisa_si_alguna_llamada_termino_por_length(self):
        linea = await self.linea(
            [[tool("descubrir")], ["Mirá [[1]]"]], fines=["stop", "length"]
        )

        self.assertIn("cortado_por_largo=si", linea)

    async def test_sin_cortes_dice_no(self):
        linea = await self.linea([["Hola"]], fines=["stop"])

        self.assertIn("cortado_por_largo=no", linea)

    async def test_lleva_los_segundos_de_cada_llamada_y_el_total(self):
        with patch("chatbot.orquestador._reloj", side_effect=[100.0, 104.2]):
            linea = await self.linea(
                [[tool("descubrir")], ["Mirá [[1]]"]], segundos=[1.5, 2.25]
            )

        self.assertIn("segundos_por_llamada=1.5,2.2", linea)
        self.assertIn("segundos_total=4.2", linea)

    async def test_no_lleva_texto_de_la_pregunta_ni_de_la_respuesta(self):
        with self.assertLogs("chatbot.orquestador", level="INFO") as log:
            await self.correr([["Respuesta secreta"]], texto="pregunta secreta")

        todo = "\n".join(log.output)
        self.assertNotIn("secreta", todo)


# Datos reales mínimos de TMDB: Dune (2021) y Dune: Parte dos (2024) son de la misma
# colección, «Dune Collection». Arrival y Contact no son de ninguna.
DUNE, DUNE_2, ARRIVAL, CONTACT = 438631, 693134, 329865, 686
DUNE_COLLECTION = 726871


def servicio_de_tmdb(colecciones=None, fallan=(), espera=None):
    """Un `get_catalog_service` de mentira: `get_movie_detail` según `colecciones`.

    `colecciones` es `{id_tmdb: id de colección}`; el resto devuelve
    `belongs_to_collection: None`, como TMDB con una película suelta. `fallan` son
    los ids que dan error. `espera` es una función que corre antes de contestar
    (para simular lentitud o forzar que las llamadas sean simultáneas).
    """
    colecciones = colecciones or {}
    servicio = MagicMock()

    def detalle(id_tmdb):
        if espera:
            espera()
        if id_tmdb in fallan:
            raise TMDBError("HTTP 503")
        coleccion = colecciones.get(id_tmdb)
        return {
            "id": id_tmdb,
            "belongs_to_collection": (
                {"id": coleccion, "name": "Dune Collection"} if coleccion else None
            ),
        }

    servicio.get_movie_detail.side_effect = detalle
    return servicio


def consultados(servicio):
    """Los ids de película cuyo detalle se pidió, sin importar el orden."""
    return sorted(c.args[0] for c in servicio.get_movie_detail.call_args_list)


class UnaPartePorSagaTests(SimpleTestCase):
    """`una_parte_por_saga`: dos películas de la misma colección no llevan dos tarjetas."""

    def setUp(self):
        self.dune = titulo_de(DUNE, "Dune", 2021)
        self.dune_2 = titulo_de(DUNE_2, "Dune: Parte dos", 2024)
        self.arrival = titulo_de(ARRIVAL, "Arrival", 2016)
        self.contact = titulo_de(CONTACT, "Contact", 1997)

    def correr(self, titulos, servicio, **extra):
        with patch("chatbot.marcadores.get_catalog_service", return_value=servicio):
            return una_parte_por_saga(titulos, **extra)

    def test_dos_de_la_misma_coleccion_dejan_una_y_entra_la_siguiente(self):
        servicio = servicio_de_tmdb({DUNE: DUNE_COLLECTION, DUNE_2: DUNE_COLLECTION})

        tarjetas, descartadas = self.correr(
            [self.dune, self.dune_2, self.arrival, self.contact], servicio
        )

        self.assertEqual(tarjetas, [self.dune, self.arrival, self.contact])
        self.assertEqual(descartadas, 1)

    def test_se_queda_con_la_primera_que_el_texto_nombro(self):
        servicio = servicio_de_tmdb({DUNE: DUNE_COLLECTION, DUNE_2: DUNE_COLLECTION})

        tarjetas, _ = self.correr([self.dune_2, self.dune, self.arrival], servicio)

        self.assertEqual(tarjetas, [self.dune_2, self.arrival])

    def test_sin_coleccion_no_cambia_nada(self):
        servicio = servicio_de_tmdb()

        tarjetas, descartadas = self.correr(
            [self.dune, self.dune_2, self.arrival, self.contact], servicio
        )

        self.assertEqual(tarjetas, [self.dune, self.dune_2, self.arrival])
        self.assertEqual(descartadas, 0)

    def test_las_series_no_piden_detalle_ni_se_descartan(self):
        serie = titulo_de(1396, "Breaking Bad", 2008, tipo="tv")
        otra = titulo_de(1399, "Game of Thrones", 2011, tipo="tv")
        servicio = servicio_de_tmdb()

        tarjetas, descartadas = self.correr([serie, otra, self.arrival], servicio)

        self.assertEqual(tarjetas, [serie, otra, self.arrival])
        self.assertEqual(descartadas, 0)
        # La única película no tiene con qué chocar: no hace falta preguntar.
        servicio.get_movie_detail.assert_not_called()

    def test_una_serie_con_el_mismo_id_que_una_pelicula_de_saga_no_se_confunde(self):
        serie = titulo_de(DUNE_2, "Una serie", 2020, tipo="tv")
        servicio = servicio_de_tmdb({DUNE: DUNE_COLLECTION, DUNE_2: DUNE_COLLECTION})

        tarjetas, descartadas = self.correr([self.dune, serie, self.arrival], servicio)

        self.assertEqual(tarjetas, [self.dune, serie, self.arrival])
        self.assertEqual(descartadas, 0)

    def test_una_serie_con_el_id_de_una_pelicula_de_la_misma_tanda_no_se_descarta(self):
        # Ids de cine y series son independientes en TMDB: la serie 438631 no es
        # Dune y no hereda su colección aunque las dos estén en la misma tanda
        # (lo marcó PR-Agent el 14/11/2026).
        serie = titulo_de(DUNE, "Una serie", 2020, tipo="tv")
        servicio = servicio_de_tmdb({DUNE: DUNE_COLLECTION})

        tarjetas, descartadas = self.correr([self.dune, serie, self.arrival], servicio)

        self.assertEqual(tarjetas, [self.dune, serie, self.arrival])
        self.assertEqual(descartadas, 0)

    def test_con_una_sola_pelicula_no_se_pide_ningun_detalle(self):
        servicio = servicio_de_tmdb()

        tarjetas, descartadas = self.correr([self.dune], servicio)

        self.assertEqual((tarjetas, descartadas), ([self.dune], 0))
        servicio.get_movie_detail.assert_not_called()

    def test_sin_titulos_devuelve_vacio_sin_llamar_a_tmdb(self):
        servicio = servicio_de_tmdb()

        self.assertEqual(self.correr([], servicio), ([], 0))
        servicio.get_movie_detail.assert_not_called()

    def test_pide_solo_los_detalles_que_hacen_falta_para_llenar_el_tope(self):
        # Cinco películas sueltas: con las tres primeras ya hay tope, no se miran más.
        cinco = [titulo_de(i, f"Peli {i}") for i in range(1, 6)]
        servicio = servicio_de_tmdb()

        tarjetas, _ = self.correr(cinco, servicio)

        self.assertEqual(tarjetas, cinco[:3])
        self.assertEqual(consultados(servicio), [1, 2, 3])

    def test_un_descarte_pide_solo_el_detalle_de_la_que_entra_en_su_lugar(self):
        servicio = servicio_de_tmdb({DUNE: DUNE_COLLECTION, DUNE_2: DUNE_COLLECTION})
        quinta = titulo_de(99, "Otra")

        self.correr(
            [self.dune, self.dune_2, self.arrival, self.contact, quinta], servicio
        )

        self.assertEqual(
            consultados(servicio), sorted([DUNE, DUNE_2, ARRIVAL, CONTACT])
        )

    def test_pide_los_detalles_en_paralelo(self):
        # Cada llamada espera a que llegue otra: en fila nunca coincidirían (la barrera
        # vence a los 2 s, la llamada falla y no habría descarte).
        barrera = threading.Barrier(2, timeout=2)
        servicio = servicio_de_tmdb(
            {DUNE: DUNE_COLLECTION, DUNE_2: DUNE_COLLECTION}, espera=barrera.wait
        )

        tarjetas, descartadas = self.correr([self.dune, self.dune_2], servicio)

        self.assertEqual((tarjetas, descartadas), ([self.dune], 1))

    def test_si_tmdb_falla_la_tarjeta_se_arma_como_hoy(self):
        servicio = servicio_de_tmdb(
            {DUNE: DUNE_COLLECTION, DUNE_2: DUNE_COLLECTION}, fallan={DUNE_2}
        )

        tarjetas, descartadas = self.correr(
            [self.dune, self.dune_2, self.arrival, self.contact], servicio
        )

        self.assertEqual(tarjetas, [self.dune, self.dune_2, self.arrival])
        self.assertEqual(descartadas, 0)

    def test_un_error_inesperado_tampoco_rompe(self):
        servicio = MagicMock()
        servicio.get_movie_detail.side_effect = ValueError("respuesta rara")

        tarjetas, descartadas = self.correr([self.dune, self.dune_2], servicio)

        self.assertEqual((tarjetas, descartadas), ([self.dune, self.dune_2], 0))

    def test_un_detalle_sin_el_campo_o_con_otra_forma_cuenta_como_sin_coleccion(self):
        servicio = MagicMock()
        servicio.get_movie_detail.return_value = {"id": 1}

        tarjetas, descartadas = self.correr([self.dune, self.dune_2], servicio)

        self.assertEqual((tarjetas, descartadas), ([self.dune, self.dune_2], 0))

    def test_si_tmdb_tarda_mas_que_el_presupuesto_sigue_sin_esperar(self):
        liberar = threading.Event()
        self.addCleanup(liberar.set)
        servicio = servicio_de_tmdb(
            {DUNE: DUNE_COLLECTION, DUNE_2: DUNE_COLLECTION},
            espera=lambda: liberar.wait(5),
        )

        inicio = time.monotonic()
        tarjetas, descartadas = self.correr(
            [self.dune, self.dune_2, self.arrival], servicio, presupuesto=0.2
        )

        self.assertLess(time.monotonic() - inicio, 1.5)
        self.assertEqual(tarjetas, [self.dune, self.dune_2, self.arrival])
        self.assertEqual(descartadas, 0)


class SagasEnElTurnoTests(BaseMarcadores):
    """Las sagas conectadas al orquestador: tarjetas, log y texto."""

    def setUp(self):
        super().setUp()
        self.peliculas = [
            pelicula_de_mentira(DUNE, "Dune", 2021),
            pelicula_de_mentira(DUNE_2, "Dune: Parte dos", 2024),
            pelicula_de_mentira(ARRIVAL, "Arrival", 2016),
            pelicula_de_mentira(CONTACT, "Contact", 1997),
        ]
        self.tmdb = servicio_de_tmdb({DUNE: DUNE_COLLECTION, DUNE_2: DUNE_COLLECTION})
        parche = patch("chatbot.marcadores.get_catalog_service", return_value=self.tmdb)
        parche.start()
        self.addCleanup(parche.stop)

    async def test_la_segunda_parte_no_lleva_tarjeta_y_entra_la_siguiente(self):
        with self.assertLogs("chatbot.orquestador", level="INFO") as log:
            eventos = await self.correr(
                [[tool("descubrir")], ["Mirá [[1]], [[2]], [[3]] y [[4]]."]]
            )

        self.assertEqual(
            [t["id_tmdb"] for t in eventos[-1].tarjetas], [DUNE, ARRIVAL, CONTACT]
        )
        linea = next(m for m in log.output if "Turno:" in m)
        self.assertIn("saga_descartadas=1", linea)
        self.assertIn("tarjetas=marcadores", linea)

    async def test_el_texto_nombra_igual_las_dos_partes(self):
        eventos = await self.correr([[tool("descubrir")], ["Mirá [[1]] y [[2]]."]])

        self.assertEqual(
            eventos[-1].texto,
            "Mirá **Dune** (2021) y **Dune: Parte dos** (2024).",
        )
        self.assertEqual([t["id_tmdb"] for t in eventos[-1].tarjetas], [DUNE])

    async def test_sin_sagas_el_log_dice_cero(self):
        self.tmdb = servicio_de_tmdb()
        with patch("chatbot.marcadores.get_catalog_service", return_value=self.tmdb):
            with self.assertLogs("chatbot.orquestador", level="INFO") as log:
                await self.correr([[tool("descubrir")], ["Mirá [[1]] y [[2]]."]])

        self.assertIn(
            "saga_descartadas=0", next(m for m in log.output if "Turno:" in m)
        )

    async def linea_del_turno(self, respuesta):
        with self.assertLogs("chatbot.orquestador", level="INFO") as log:
            await self.correr([[tool("descubrir")], [respuesta]])
        return next(m for m in log.output if "Turno:" in m)

    async def test_el_cuarto_titulo_cuenta_como_sin_tarjeta(self):
        self.tmdb.get_movie_detail.side_effect = None
        self.tmdb.get_movie_detail.return_value = {}

        linea = await self.linea_del_turno("Mirá [[1]], [[2]], [[3]] y [[4]].")

        self.assertIn("saga_descartadas=0 titulos_sin_tarjeta=1 ", linea)

    async def test_una_parte_de_saga_no_cuenta_como_sin_tarjeta(self):
        linea = await self.linea_del_turno("Mirá [[1]], [[2]], [[3]] y [[4]].")

        self.assertIn("saga_descartadas=1 titulos_sin_tarjeta=0 ", linea)

    async def test_repetir_un_titulo_no_cuenta_dos_veces(self):
        linea = await self.linea_del_turno("Mirá [[3]], [[4]] y de nuevo [[3]].")

        self.assertIn("titulos_sin_tarjeta=0 ", linea)

    async def test_la_red_sin_marcadores_tambien_cuenta(self):
        self.tmdb.get_movie_detail.side_effect = None
        self.tmdb.get_movie_detail.return_value = {}
        self.peliculas = [
            pelicula_de_mentira(n, titulo, 2000 + n)
            for n, titulo in enumerate(("Moon", "Arrival", "Contact", "Sunshine"), 1)
        ]

        linea = await self.linea_del_turno("Moon, Arrival, Contact y Sunshine.")

        self.assertIn("tarjetas=red_sin_marcadores", linea)
        self.assertIn("titulos_sin_tarjeta=1 ", linea)

    async def test_sin_recomendaciones_el_log_dice_cero(self):
        linea = await self.linea_del_turno("No encontré nada.")

        self.assertIn("titulos_sin_tarjeta=0 ", linea)

    async def test_una_sola_pelicula_no_consulta_a_tmdb(self):
        await self.correr([[tool("descubrir")], ["Mirá [[1]]."]])

        self.tmdb.get_movie_detail.assert_not_called()

    async def test_tmdb_caido_deja_las_tarjetas_como_antes(self):
        self.tmdb.get_movie_detail.side_effect = TMDBError("HTTP 503")

        eventos = await self.correr(
            [[tool("descubrir")], ["Mirá [[1]], [[2]] y [[3]]."]]
        )

        self.assertEqual(
            [t["id_tmdb"] for t in eventos[-1].tarjetas], [DUNE, DUNE_2, ARRIVAL]
        )

    async def test_la_red_sin_marcadores_tambien_respeta_la_saga(self):
        # Sin `[[n]]` el texto nombra las cuatro: la red arma las tarjetas igual.
        eventos = await self.correr(
            [
                [tool("descubrir")],
                ["Te van a gustar Dune, Dune: Parte dos, Arrival y Contact."],
            ]
        )

        self.assertEqual(
            [t["id_tmdb"] for t in eventos[-1].tarjetas], [DUNE, ARRIVAL, CONTACT]
        )
