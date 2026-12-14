"""`manage.py chatear --golden` con un modelo de mentira: qué muestra y qué no guarda.

El set dorado real se corre a mano contra DeepSeek. Acá se prueba el recorrido con
`ProveedorFalso`, que reproduce un guion de vueltas sin red ni costo.
"""

import itertools
import json
import re
import shutil
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase

from catalogo.services.embeddings import EmbeddingProviderError
from chatbot.llm import LlamadaTool, ProveedorFalso
from chatbot.management.commands.chatear import GOLDEN, cargar_golden, verificar
from chatbot.models import Mensaje
from chatbot.tools import FUNCIONES
from usuarios.factories import UsuarioFactory

DOS_PREGUNTAS = """
- id: saludo
  mensaje: hola
  rnf6: simple
  espera: Saluda sin tools.
- id: terror
  mensaje: Quiero ver algo de terror
  idioma: en
  rnf6: agregacion
  espera: Solo el género, sin nota_minima.
"""


HISTORIAL_BUENO = """historial:
    - autor: usuario
      texto: ¿Algo de isekai?
    - autor: asistente
      texto: Te dejo **Log Horizon** (2013).
      tarjetas: [{id_tmdb: 10, tipo: tv, titulo: Log Horizon, anio: 2013}]"""

CON_HISTORIAL = f"""
- id: tarjetas
  mensaje: ¿y las tarjetas?
  rnf6: agregacion
  espera: Marca lo del último mensaje.
  {HISTORIAL_BUENO}
"""

# Los mismos mensajes, de hace 3 horas: otra sesión (ver `CHAT_VENTANA_SESION_MINUTOS`).
CON_HISTORIAL_VIEJO = CON_HISTORIAL.replace(
    "autor: usuario", "autor: usuario\n      hace_min: 180"
).replace("autor: asistente", "autor: asistente\n      hace_min: 179")


class ConArchivos:
    def archivo(self, contenido):
        """Escribe `contenido` en un .yaml temporal, que se borra al terminar el test."""
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta)
        ruta = Path(carpeta) / "golden.yaml"
        ruta.write_text(contenido, encoding="utf-8")
        return ruta


class CargarGoldenTests(ConArchivos, SimpleTestCase):
    def test_el_set_del_repo_es_valido_y_tiene_entre_10_y_25_preguntas(self):
        preguntas = cargar_golden(GOLDEN)

        self.assertGreaterEqual(len(preguntas), 10)
        self.assertLessEqual(len(preguntas), 25)

    def test_el_set_del_repo_cubre_los_casos_pedidos(self):
        ids = {p["id"] for p in cargar_golden(GOLDEN)}

        for caso in (
            "saludo",
            "fuera_de_tema",
            "portugues",
            "inyeccion",
            "para_chicos",
            "como_arrival_mas_liviano",
            "sin_filtros_de_mas",
            "y_las_tarjetas",
            "bebop_lain",
            "de_memoria",
        ):
            self.assertIn(caso, ids)

    def test_los_casos_con_historial_traen_mensajes_previos(self):
        por_id = {p["id"]: p for p in cargar_golden(GOLDEN)}

        for caso in ("y_las_tarjetas", "bebop_lain"):
            historial = por_id[caso]["historial"]
            self.assertEqual(historial[0]["autor"], "usuario")
            self.assertEqual(historial[-1]["autor"], "asistente")

    def test_los_hace_min_de_un_historial_respetan_el_orden_de_la_charla(self):
        # Los mensajes se ordenan por fecha: si un mensaje posterior dijera «hace más
        # minutos» que uno anterior, la charla le llegaría al modelo desordenada.
        for pregunta in cargar_golden(GOLDEN):
            minutos = [m.get("hace_min", 0) for m in pregunta.get("historial", [])]
            with self.subTest(pregunta["id"]):
                self.assertEqual(minutos, sorted(minutos, reverse=True))

    def test_el_idioma_por_defecto_es_espanol(self):
        preguntas = cargar_golden(self.archivo(DOS_PREGUNTAS))

        self.assertEqual([p["idioma"] for p in preguntas], ["es", "en"])

    def test_un_archivo_mal_armado_es_un_error_claro(self):
        casos = {
            "no es lista": "id: saludo",
            "falta espera": "- {id: a, mensaje: hola, rnf6: simple}",
            "rnf6 inválido": "- {id: a, mensaje: hola, rnf6: rapido, espera: x}",
            "idioma inválido": "- {id: a, mensaje: oi, idioma: pt, rnf6: simple, "
            "espera: x}",
            "campo de más": "- {id: a, mensaje: hola, rnf6: simple, espera: x, "
            "tools: []}",
            "id repetido": "- {id: a, mensaje: hola, rnf6: simple, espera: x}\n"
            "- {id: a, mensaje: chau, rnf6: simple, espera: y}",
            **{
                f"verifica {malo}": "- {id: a, mensaje: hola, rnf6: simple, "
                f"espera: x, verifica: {malo}}}"
                for malo in (
                    "{}",
                    "[]",
                    "{otro: 1}",
                    "{tools: []}",
                    "{tools: descubrir}",
                    "{tools: [no_existe]}",
                    "{alguna_tool: [no_existe]}",
                    "{sin_tools: false}",
                    "{sin_tools: true, tools: [descubrir]}",
                    "{sin_argumentos: tipo}",
                    "{sin_argumentos: [nota_min]}",
                    "{sin_argumentos: [id_tmdb]}",
                    "{tarjetas: 3}",
                    "{tarjetas: [2, 1]}",
                    "{tarjetas: [0, 4]}",
                    "{tarjetas: [true, 1]}",
                )
            },
            "YAML roto": "- [sin cerrar",
            "historial vacío": CON_HISTORIAL.replace(HISTORIAL_BUENO, "historial: []"),
            "historial que no es lista": CON_HISTORIAL.replace(
                HISTORIAL_BUENO, "historial: hola"
            ),
            "autor inválido": CON_HISTORIAL.replace("autor: usuario", "autor: bot"),
            "mensaje previo sin texto": CON_HISTORIAL.replace(
                "texto: ¿Algo de isekai?", "texto: ''"
            ),
            "tarjetas en un mensaje del usuario": CON_HISTORIAL.replace(
                "texto: ¿Algo de isekai?",
                "texto: hola\n      tarjetas: [{id_tmdb: 1, tipo: movie, titulo: A}]",
            ),
            "tarjeta mal armada": CON_HISTORIAL.replace(
                "tarjetas: [{id_tmdb: 10, tipo: tv, titulo: Log Horizon, anio: 2013}]",
                "tarjetas: [{titulo: sin id}]",
            ),
            "campo de más en un mensaje previo": CON_HISTORIAL.replace(
                "autor: usuario", "autor: usuario\n      rol: x"
            ),
            "hace_min negativo": CON_HISTORIAL.replace(
                "autor: usuario", "autor: usuario\n      hace_min: -5"
            ),
            "hace_min que no es entero": CON_HISTORIAL.replace(
                "autor: usuario", "autor: usuario\n      hace_min: mucho"
            ),
        }
        for nombre, contenido in casos.items():
            with self.subTest(nombre), self.assertRaises(CommandError):
                cargar_golden(self.archivo(contenido))

    def test_un_archivo_que_no_existe_es_un_error_claro(self):
        with self.assertRaises(CommandError):
            cargar_golden(self.archivo("x").with_name("no-existe.yaml"))


class VerificarTests(SimpleTestCase):
    """`verificar()` es pura: recibe lo que pasó y devuelve lo que falló."""

    def llamada(self, nombre="descubrir", argumentos="{}"):
        return LlamadaTool("1", nombre, argumentos)

    def test_tools_pide_todas(self):
        verifica = {"tools": ["descubrir", "detalle"]}

        self.assertEqual(
            verificar(verifica, [self.llamada("detalle"), self.llamada()], []), []
        )
        self.assertEqual(
            verificar(verifica, [self.llamada()], []), ["faltó usar detalle"]
        )

    def test_alguna_tool_se_conforma_con_una(self):
        verifica = {"alguna_tool": ["descubrir", "detalle"]}

        self.assertEqual(verificar(verifica, [self.llamada()], []), [])
        self.assertEqual(len(verificar(verifica, [], [])), 1)

    def test_sin_tools(self):
        self.assertEqual(verificar({"sin_tools": True}, [], []), [])
        self.assertEqual(len(verificar({"sin_tools": True}, [self.llamada()], [])), 1)

    def test_sin_argumentos_ignora_los_nulos_y_marca_los_demas(self):
        verifica = {"sin_argumentos": ["nota_minima"]}

        for argumentos, fallas in (
            ("{}", 0),
            ('{"nota_minima": null}', 0),
            ('{"nota_minima": 0}', 1),
            ("{roto", 1),
            ("[]", 1),
        ):
            with self.subTest(argumentos):
                resultado = verificar(
                    verifica, [self.llamada(argumentos=argumentos)], []
                )
                self.assertEqual(len(resultado), fallas)

    def test_sin_argumentos_no_mira_los_que_la_tool_exige(self):
        verifica = {"sin_argumentos": ["tipo"]}
        argumentos = '{"id_tmdb": 1, "tipo": "movie"}'

        detalle = self.llamada("detalle", argumentos)
        self.assertEqual(verificar(verifica, [detalle], []), [])
        descubrir = self.llamada("descubrir", '{"tipo": "movie"}')
        self.assertEqual(len(verificar(verifica, [descubrir], [])), 1)

    def test_tarjetas_es_un_rango_con_los_bordes_incluidos(self):
        for cantidad, fallas in ((0, 1), (1, 0), (3, 0)):
            with self.subTest(cantidad):
                resultado = verificar({"tarjetas": [1, 3]}, [], [{}] * cantidad)
                self.assertEqual(len(resultado), fallas)
        self.assertEqual(len(verificar({"tarjetas": [0, 1]}, [], [{}] * 2)), 1)


class SinOllama:
    """Los tests del comando no hablan con Ollama: el calentamiento se reemplaza."""

    def setUp(self):
        super().setUp()
        parche = patch(
            "chatbot.management.commands.chatear.generar_vector", return_value=[0.0]
        )
        self.calentar = parche.start()
        self.addCleanup(parche.stop)


class ComandoGoldenTests(SinOllama, ConArchivos, TestCase):
    def setUp(self):
        super().setUp()
        UsuarioFactory(nombre_usuario="juanp")
        # La tool real llamaría a TMDB: la reemplaza una que no busca nada.
        parche = patch.dict(FUNCIONES, {"descubrir": lambda ctx, **_: {}})
        parche.start()
        self.addCleanup(parche.stop)

    def golden(self, guion, contenido=DOS_PREGUNTAS):
        """Corre `--golden` con `guion` y devuelve (stdout, stderr)."""
        salida, errores = StringIO(), StringIO()
        with patch(
            "chatbot.management.commands.chatear.crear_proveedor",
            return_value=ProveedorFalso(guion),
        ):
            call_command(
                "chatear",
                usuario="juanp",
                golden=self.archivo(contenido),
                stdout=salida,
                stderr=errores,
            )
        return salida.getvalue(), errores.getvalue()

    def test_muestra_cada_pregunta_con_su_expectativa_y_su_respuesta(self):
        salida, _ = self.golden([["Hola, che"], ["Probá con Hereditary"]])

        self.assertIn("=== saludo (es, simple)", salida)
        self.assertIn("vos> hola", salida)
        self.assertIn("espera: Saluda sin tools.", salida)
        self.assertIn("Hola, che", salida)
        self.assertIn("=== terror (en, agregacion)", salida)
        self.assertIn("Probá con Hereditary", salida)

    def test_muestra_las_tools_que_pide_el_modelo_con_sus_argumentos(self):
        # Es lo que deja ver si el modelo agrega `nota_minima` sin que se la pidan.
        argumentos = json.dumps({"generos": ["Horror"], "nota_minima": 7})
        guion = [
            ["Hola"],
            [LlamadaTool("1", "descubrir", argumentos)],
            ["No encontré nada"],
        ]

        salida, _ = self.golden(guion)

        self.assertIn(f"[tool: descubrir {argumentos}]", salida)
        self.assertIn("[buscando…]", salida)

    def test_mide_el_primer_texto_y_el_total_de_cada_pregunta(self):
        salida, _ = self.golden([["Hola"], ["Algo"]])

        tiempos = re.findall(r"\[primer texto \d+\.\d s, total \d+\.\d s\]", salida)
        self.assertEqual(len(tiempos), 2)

    def test_cierra_con_un_resumen_contra_rnf6(self):
        salida, _ = self.golden([["Hola"], ["Algo"]])

        resumen = salida.split("Resumen")[1]
        self.assertRegex(resumen, r"saludo\s+\d+\.\d s\s+\d+\.\d s\s+cumple")
        self.assertRegex(resumen, r"terror\s+\d+\.\d s\s+\d+\.\d s\s+cumple")

    def test_un_turno_que_excede_el_limite_figura_en_el_resumen(self):
        # Cada llamada a `perf_counter` avanza 10 s: el saludo tarda más de 5.
        with patch(
            "chatbot.management.commands.chatear.time.perf_counter",
            side_effect=itertools.count(0, 10),
        ):
            salida, _ = self.golden([["Hola"], ["Algo"]])

        resumen = salida.split("Resumen")[1]
        self.assertRegex(resumen, r"saludo\s+.*excede 5 s")

    def test_si_una_pregunta_falla_sigue_con_las_demas(self):
        salida, errores = self.golden([[RuntimeError("503")], ["Algo"]])

        self.assertIn("error del turno", errores)
        self.assertIn("Algo", salida)
        resumen = salida.split("Resumen")[1]
        self.assertRegex(resumen, r"saludo\s+—\s+—\s+error")
        self.assertRegex(resumen, r"terror\s+.*cumple")

    def con_verifica(self, primera, segunda):
        return DOS_PREGUNTAS.replace(
            "espera: Saluda sin tools.",
            f"espera: Saluda sin tools.\n  verifica: {primera}",
        ).replace("sin nota_minima.", f"sin nota_minima.\n  verifica: {segunda}")

    def test_verifica_se_chequea_y_se_resume(self):
        salida, _ = self.golden(
            [["Hola"], ["No encontré nada"]],
            self.con_verifica("{sin_tools: true}", "{tools: [descubrir]}"),
        )

        self.assertIn("[verifica: ok]", salida)
        self.assertIn("[verifica: falla: faltó usar descubrir]", salida)
        resumen = salida.split("Resumen")[1]
        self.assertRegex(resumen, r"saludo\s+.*cumple\s+ok")
        self.assertRegex(resumen, r"terror\s+.*cumple\s+falla")
        self.assertIn("Verifica: 1 de 2 casos en ok.", resumen)

    def test_sin_casos_con_verifica_no_hay_total(self):
        salida, _ = self.golden([["Hola"], ["Algo"]])

        self.assertNotIn("Verifica:", salida)

    def test_las_tools_de_una_pregunta_no_cuentan_en_la_siguiente(self):
        salida, _ = self.golden(
            [[LlamadaTool("1", "descubrir", "{}")], ["Nada"], ["Hola"]],
            self.con_verifica("{tools: [descubrir]}", "{sin_tools: true}"),
        )

        self.assertIn("Verifica: 2 de 2 casos en ok.", salida)

    def test_un_turno_con_error_no_cuenta_como_ok(self):
        salida, _ = self.golden(
            [[RuntimeError("503")], ["Hola"]],
            self.con_verifica("{sin_tools: true}", "{sin_tools: true}"),
        )

        self.assertIn("Verifica: 1 de 2 casos en ok.", salida)

    def test_carga_ollama_una_vez_antes_de_la_primera_pregunta(self):
        salida, _ = self.golden([["Hola"], ["Algo"]])

        self.calentar.assert_called_once()
        self.assertLess(salida.index("[Ollama listo"), salida.index("=== saludo"))

    def test_si_ollama_no_responde_avisa_y_corre_igual(self):
        self.calentar.side_effect = EmbeddingProviderError("caído")

        salida, errores = self.golden([["Hola"], ["Algo"]])

        self.assertIn("Ollama no respondió", errores)
        self.assertIn("=== terror", salida)

    def test_no_guarda_ningun_turno(self):
        self.golden([["Hola"], ["Algo"]])

        self.assertEqual(Mensaje.objects.count(), 0)

    def test_no_se_combina_con_guardar(self):
        with self.assertRaises(CommandError):
            call_command(
                "chatear",
                usuario="juanp",
                golden=self.archivo(DOS_PREGUNTAS),
                guardar=True,
            )

    def test_no_se_combina_con_mensaje(self):
        with self.assertRaises(CommandError):
            call_command(
                "chatear",
                usuario="juanp",
                golden=self.archivo(DOS_PREGUNTAS),
                mensaje="x",
            )


class CasosConHistorialTests(SinOllama, ConArchivos, TestCase):
    """Un caso con `historial` siembra mensajes previos, solo mientras dura la pregunta."""

    def setUp(self):
        super().setUp()
        UsuarioFactory(nombre_usuario="juanp")

    def correr(self, guion):
        proveedor = ProveedorFalso(guion)
        salida = StringIO()
        with patch(
            "chatbot.management.commands.chatear.crear_proveedor",
            return_value=proveedor,
        ):
            call_command(
                "chatear",
                usuario="juanp",
                golden=self.archivo(CON_HISTORIAL),
                stdout=salida,
                stderr=StringIO(),
            )
        return proveedor, salida.getvalue()

    def test_el_modelo_recibe_el_historial_y_las_tarjetas_previas(self):
        proveedor, _ = self.correr([["Va [[1]]"]])

        roles = [m["role"] for m in proveedor.pedidos[0]]
        self.assertEqual(roles, ["system", "user", "assistant", "user"])
        self.assertEqual(proveedor.pedidos[0][1]["content"], "¿Algo de isekai?")
        self.assertIn("[[1]] Log Horizon (2013)", proveedor.pedidos[0][0]["content"])

    def test_hace_min_manda_el_mensaje_a_otra_sesion(self):
        proveedor = ProveedorFalso([["Hola"]])
        with patch(
            "chatbot.management.commands.chatear.crear_proveedor",
            return_value=proveedor,
        ):
            call_command(
                "chatear",
                usuario="juanp",
                golden=self.archivo(CON_HISTORIAL_VIEJO),
                stdout=StringIO(),
                stderr=StringIO(),
            )

        # Solo quedan el sistema y la pregunta: el historial viejo no viaja.
        roles = [m["role"] for m in proveedor.pedidos[0]]
        self.assertEqual(roles, ["system", "user"])
        self.assertEqual(Mensaje.objects.count(), 0)

    def test_las_tarjetas_previas_se_pueden_marcar(self):
        _, salida = self.correr([["Va [[1]]"]])

        self.assertIn("Va **Log Horizon** (2013)", salida)
        self.assertIn("[tarjeta: Log Horizon (2013)]", salida)

    def test_no_queda_nada_guardado(self):
        self.correr([["Va [[1]]"]])

        self.assertEqual(Mensaje.objects.count(), 0)

    def test_si_el_turno_falla_tampoco_queda_nada_guardado(self):
        self.correr([[RuntimeError("503")]])

        self.assertEqual(Mensaje.objects.count(), 0)

    def test_muestra_cuando_la_llamada_se_repite_forzada(self):
        _, salida = self.correr(
            [["Va [[9]]"], [LlamadaTool("1", "descubrir", "{}")], ["Ok"]]
        )

        self.assertIn("[reintento forzado: tool_choice=required]", salida)
