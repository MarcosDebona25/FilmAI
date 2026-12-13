"""Una renovación sin arreglo borra las cookies de sesión (issue #253)."""

from datetime import timedelta

from django.core.cache import cache
from django.test import Client, TestCase
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from .factories import UsuarioFactory

URL = "/api/auth/token/refresh/"


class RenovacionBorraCookiesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = UsuarioFactory()

    def renovar(self, refresh, client=None):
        """Renueva como el navegador: la `refresh` va en la cookie."""
        client = client or Client()
        client.cookies["refresh"] = str(refresh)
        client.cookies["access"] = "access-viejo"
        return client.post(URL)

    def assertBorradas(self, response):
        for nombre in ("access", "refresh"):
            cookie = response.cookies.get(nombre)
            self.assertIsNotNone(cookie, f"no se borró «{nombre}»")
            self.assertEqual(cookie.value, "")
            self.assertEqual(cookie["max-age"], 0)

    def assertIntactas(self, response):
        for nombre in ("access", "refresh"):
            self.assertNotIn(nombre, response.cookies)

    def test_refresh_anulada_hace_rato_borra_las_cookies(self):
        """El caso del issue: la cookie vieja se borra y no vuelve a mandarse."""
        refresh = RefreshToken.for_user(self.usuario)
        refresh.blacklist()
        BlacklistedToken.objects.update(
            blacklisted_at=timezone.now() - timedelta(minutes=5)
        )
        response = self.renovar(refresh)
        self.assertEqual(response.status_code, 401, response.content)
        self.assertBorradas(response)

    def test_refresh_de_un_usuario_borrado_borra_las_cookies(self):
        refresh = RefreshToken.for_user(self.usuario)
        self.usuario.delete()
        response = self.renovar(refresh)
        self.assertEqual(response.status_code, 401, response.content)
        self.assertBorradas(response)

    def test_cookie_ilegible_borra_las_cookies(self):
        response = self.renovar("esto-no-es-un-jwt")
        self.assertEqual(response.status_code, 401, response.content)
        self.assertBorradas(response)

    def test_carrera_entre_pestanias_no_borra_las_cookies_nuevas(self):
        """Dos pestañas renuevan a la vez con la misma `refresh`.

        La primera la rota y recibe cookies nuevas; la segunda llega con la
        vieja (recién anulada) y recibe 401 (Unauthorized). Si esa respuesta
        borrara las cookies, el navegador perdería las nuevas de la primera.
        """
        refresh = RefreshToken.for_user(self.usuario)
        primera = self.renovar(refresh)
        self.assertEqual(primera.status_code, 200, primera.content)
        self.assertNotEqual(primera.cookies["refresh"].value, "")

        segunda = self.renovar(refresh)
        self.assertEqual(segunda.status_code, 401, segunda.content)
        self.assertIntactas(segunda)

    def test_refresh_en_el_cuerpo_no_toca_las_cookies(self):
        """La falla es del token del cuerpo: las cookies no tienen que ver."""
        client = Client()
        client.cookies["refresh"] = str(RefreshToken.for_user(self.usuario))
        response = client.post(
            URL, {"refresh": "token-invalido"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 401, response.content)
        self.assertIntactas(response)

    def test_falla_de_csrf_no_borra_las_cookies(self):
        """Un pedido sin el token CSRF no puede cerrar la sesión de nadie."""
        client = Client(enforce_csrf_checks=True)
        response = self.renovar(RefreshToken.for_user(self.usuario), client)
        self.assertEqual(response.status_code, 403, response.content)
        self.assertIntactas(response)

    def test_renovacion_valida_sigue_dejando_cookies_nuevas(self):
        response = self.renovar(RefreshToken.for_user(self.usuario))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertNotEqual(response.cookies["access"].value, "")
        self.assertNotEqual(response.cookies["refresh"].value, "")
