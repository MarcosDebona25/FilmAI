"""Servicio extraído: las cuatro variantes conservan su formato anterior."""

from types import SimpleNamespace
from unittest.mock import patch

from django.core import mail
from django.test import SimpleTestCase, override_settings

from filmai.correos.servicio import CASOS, enviar_correo


# `CORREOS_URL_LOGO` vacío: el `.env` local puede traer una URL pública del logo y
# estos tests esperan el que sirve `FRONTEND_URL`, como en el CI. Los que prueban
# la URL propia la fijan ellos mismos.
@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    CORREOS_URL_LOGO="",
)
class ServicioCorreosTests(SimpleTestCase):
    def setUp(self):
        mail.outbox.clear()
        self.contexto = {
            "user": SimpleNamespace(nombre="Correo", apellido="Servicio"),
            "activate_url": "https://filmai.test/confirm-email/key/",
            "reset_url": "https://filmai.test/reset-password/uid/token/",
        }

    def test_cuatro_casos_se_envian_con_formatos_previos(self):
        """Los cuatro casos salen con texto y HTML (OT-51 suma el de la notificación)."""
        for caso in sorted(CASOS):
            with self.subTest(caso=caso):
                enviar_correo(caso, "correo@example.com", self.contexto, "es")
                self.assertEqual(len(mail.outbox), 1)
                correo = mail.outbox.pop()
                self.assertEqual(correo.to, ["correo@example.com"])
                self.assertTrue(correo.subject.startswith("[FilmAI]"))
                self.assertNotIn("\n", correo.subject)
                self.assertTrue(correo.body)
                self.assertEqual(len(correo.alternatives), 1)
                html, tipo = correo.alternatives[0]
                self.assertEqual(tipo, "text/html")
                self.assertIn('lang="es"', html)
                self.assertIn("Correo Servicio", html)

    def test_logo_es_el_ticket_de_la_navbar_servido_por_el_frontend(self):
        """El logo es la imagen `/correos/ticket.png` del frontend, no un glifo de texto.

        Los clientes de correo (Gmail entre ellos) no dibujan SVG en línea: la
        marca sale como PNG desde `FRONTEND_URL`, con el mismo trazado de `TicketMark`.
        """
        with self.settings(FRONTEND_URL="https://filmai.test/"):
            for caso in sorted(CASOS):
                with self.subTest(caso=caso):
                    enviar_correo(caso, "correo@example.com", self.contexto, "es")
                    html = mail.outbox[-1].alternatives[0][0]
                    self.assertIn('src="https://filmai.test/correos/ticket.png"', html)
                    self.assertNotIn("&#9733;", html)

    def test_vigencia_sale_de_la_configuracion(self):
        """Cambiar el ajuste cambia el texto, con singular y plural correctos."""
        casos = (
            (
                "confirmacion_registro",
                {"ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS": 2},
                "48 horas",
            ),
            (
                "confirmacion_correo",
                {"ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS": 1},
                "24 horas",
            ),
            ("restablecer_contrasena", {"PASSWORD_RESET_TIMEOUT": 3600}, "1 hora."),
            ("restablecer_contrasena", {"PASSWORD_RESET_TIMEOUT": 7200}, "2 horas."),
        )
        for caso, ajustes, esperado in casos:
            with self.subTest(caso=caso, ajustes=ajustes), self.settings(**ajustes):
                enviar_correo(caso, "correo@example.com", self.contexto, "es")
                correo = mail.outbox[-1]
                self.assertIn(esperado, correo.body)
                self.assertIn(esperado, correo.alternatives[0][0])

    def test_notificacion_enlaza_al_inicio_de_sesion_real(self):
        with self.settings(FRONTEND_URL="https://filmai.test"):
            enviar_correo(
                "contrasena_actualizada", "correo@example.com", self.contexto, "es"
            )
        html = mail.outbox[-1].alternatives[0][0]
        self.assertIn('href="https://filmai.test/login/"', html)
        self.assertIn("Recuperar mi cuenta", html)

    def test_html_sigue_el_diseno_del_canvas(self):
        """Los cuatro casos comparten marca, titular y colores de los correos del canvas."""
        for caso in sorted(CASOS):
            for idioma in ("en", "es"):
                with self.subTest(caso=caso, idioma=idioma):
                    enviar_correo(caso, "correo@example.com", self.contexto, idioma)
                    html = mail.outbox[-1].alternatives[0][0]
                    self.assertIn("background-color: #15151f", html)
                    # El amarillo de la marca viene del PNG del ticket, no de un fondo CSS.
                    self.assertIn("/correos/ticket.png", html)
                    self.assertIn("<h1", html)
                    self.assertIn("FilmAI", html)
                    self.assertNotIn("#e67e22", html)
                    # Sin la franja amarilla de 4 px arriba de la tarjeta (issue #175).
                    self.assertNotIn('height="4"', html)
                    self.assertNotIn("height: 4px", html)
                    enlace = self.contexto["activate_url"]
                    # Botón principal relleno en los cuatro casos: «Recuperar mi
                    # cuenta» dejó de ser un contorno (14/12/2026).
                    self.assertIn("background-color: #f5c518; color: #14110a", html)
                    self.assertNotIn("background-color: transparent", html)
                    if caso == "contrasena_actualizada":
                        # Sin fila de enlace copiable: el botón lleva al login.
                        self.assertEqual(html.count("/login/"), 1)
                    else:
                        self.assertEqual(html.count(enlace), 3)  # botón, href y texto

    def test_logo_sale_del_frontend_sin_url_propia(self):
        with self.settings(FRONTEND_URL="https://filmai.test/", CORREOS_URL_LOGO=""):
            enviar_correo(
                "confirmacion_registro", "correo@example.com", self.contexto, "es"
            )
        html = mail.outbox[-1].alternatives[0][0]
        self.assertIn('src="https://filmai.test/correos/ticket.png"', html)

    def test_logo_usa_la_url_publica_configurada(self):
        # En desarrollo Gmail no descarga imágenes de localhost (14/12/2026).
        url = "https://cdn.example.com/ticket.png"
        with self.settings(FRONTEND_URL="http://localhost:3000", CORREOS_URL_LOGO=url):
            enviar_correo(
                "confirmacion_registro", "correo@example.com", self.contexto, "es"
            )
        html = mail.outbox[-1].alternatives[0][0]
        self.assertIn(f'src="{url}"', html)
        self.assertNotIn("localhost:3000/correos/ticket.png", html)

    def test_caso_o_idioma_desconocido_no_envia(self):
        """Entradas internas inválidas se rechazan antes de encolar nada."""
        with patch("filmai.correos.servicio.enviar_correo_tarea") as tarea:
            for caso, idioma in (("otro", "es"), ("confirmacion_correo", "../")):
                with (
                    self.subTest(caso=caso, idioma=idioma),
                    self.assertRaises(ValueError),
                ):
                    enviar_correo(caso, "correo@example.com", self.contexto, idioma)
            tarea.apply_async.assert_not_called()
