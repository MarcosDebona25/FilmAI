"""Cuentas creadas desde el panel de administración (CU-016).

Nacen activas: no pasan por el correo de confirmación, así que una pendiente no
podría ingresar y la limpieza diaria la borraría.
"""

from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from .factories import UsuarioFactory
from .models import EstadoCuenta, Usuario

ALTA = "/admin/usuarios/usuario/add/"
CLAVE = "NuevaClave456!"


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AltaDesdeElAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client.force_login(UsuarioFactory(is_staff=True, is_superuser=True))

    def crear(self):
        respuesta = self.client.post(
            ALTA,
            {
                "correo": "alta@example.com",
                "nombre_usuario": "cuentanueva",
                "nombre": "Alta",
                "apellido": "Prueba",
                "fecha_nacimiento": "1990-01-01",
                "genero": "no_especifica",
                "pais": "AR",
                "password1": CLAVE,
                "password2": CLAVE,
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        return Usuario.objects.get(correo="alta@example.com")

    def test_la_cuenta_nace_activa_y_puede_ingresar(self):
        self.assertEqual(self.crear().estado, EstadoCuenta.ACTIVA)
        respuesta = Client().post(
            "/api/auth/login/",
            {"username": "alta@example.com", "password": CLAVE},
            content_type="application/json",
        )
        self.assertEqual(respuesta.status_code, 200, respuesta.content)

    def test_puede_recuperar_su_contrasena(self):
        self.crear()
        respuesta = Client().post(
            "/api/auth/password/reset/",
            {"email": "alta@example.com"},
            content_type="application/json",
        )
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual([m.to for m in mail.outbox], [["alta@example.com"]])

    def test_editar_no_reactiva_una_cuenta_de_baja(self):
        usuario = UsuarioFactory(estado=EstadoCuenta.BAJA)
        url = f"/admin/usuarios/usuario/{usuario.pk}/change/"
        formulario = self.client.get(url).context["adminform"].form
        datos = {
            campo: valor
            for campo, valor in formulario.initial.items()
            if campo in formulario.fields and valor not in (None, False, [])
        }
        self.client.post(url, {**datos, "nombre": "Cambiado"})
        usuario.refresh_from_db()
        self.assertEqual(usuario.nombre, "Cambiado")
        self.assertEqual(usuario.estado, EstadoCuenta.BAJA)
