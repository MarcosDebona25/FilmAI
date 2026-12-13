"""Validación de sesiones JWT, incluida su renovación por cookie."""

import logging
from datetime import timedelta

import jwt
from dj_rest_auth.app_settings import api_settings as rest_auth_settings
from dj_rest_auth.jwt_auth import (
    CookieTokenRefreshSerializer,
    JWTCookieAuthentication,
    get_refresh_view,
    unset_jwt_cookies,
)
from django.utils import timezone
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

logger = logging.getLogger(__name__)


# Vivía en `usuarios/views.py`; se mudó acá el 13/11/2026 para que otras apps
# (la fila «Parecidos» de la ficha, en `catalogo`) la usen sin importar un
# módulo de vistas desde otro.
class LenientJWTCookieAuthentication(JWTCookieAuthentication):
    """Variante que no revienta si la cookie JWT es inválida o está vencida.

    ``JWTCookieAuthentication.authenticate`` lanza ``AuthenticationFailed``
    cuando encuentra una cookie ``access`` que no pasa la validación (expirada,
    de otro seed, blacklistada, etc.).  Eso bloquea endpoints públicos como el
    login: el browser manda la cookie vieja, el auth falla *antes* de llegar a
    la vista y el usuario recibe 401 sin entender por qué.

    Esta sub-clase captura la excepción y devuelve ``None`` (no autenticado),
    igual que cuando no hay cookie.  El endpoint de login sigue funcionando
    porque su permission es ``AllowAny``.

    ``PermissionDenied`` (que `enforce_csrf` lanza cuando falla CSRF con
    ``JWT_AUTH_COOKIE_USE_CSRF``) NO se captura: propagarla produce un 403.
    Tragarla haría que un request sin CSRF válido pase por anónimo y el login
    pierda su protección CSRF siempre que el browser traiga alguna cookie
    ``access`` previa.
    """

    def authenticate(self, request):
        try:
            return super().authenticate(request)
        except PermissionDenied:
            raise
        except Exception:
            logger.debug(
                "Cookie JWT inválida ignorada en %s", request.path, exc_info=True
            )
            return None


class RefreshSesionSerializer(CookieTokenRefreshSerializer):
    def validate(self, attrs):
        request = self.context["request"]
        # Un token enviado explícitamente no depende de credenciales ambientales.
        if not request.data.get("refresh"):
            SessionAuthentication().enforce_csrf(request)
        token = self.extract_refresh_token()
        refresh = self.token_class(token)
        # SimpleJWT comprueba el hash de contraseña en access, pero no en refresh.
        JWTAuthentication().get_user(refresh)
        return TokenRefreshSerializer.validate(self, {"refresh": token})


# Una `refresh` anulada hace menos que esto puede ser de otra pestaña que
# renovó al mismo tiempo (issue #253).
VENTANA_ROTACION = timedelta(seconds=60)


def _anulada_hace_poco(token):
    """¿La rotación anuló esta `refresh` dentro de `VENTANA_ROTACION`?"""
    try:
        # Solo para buscar el `jti`: no autentica nada, así que no hace falta
        # verificar la firma. Un token ilegible simplemente no está anulado.
        jti = jwt.decode(token, options={"verify_signature": False}).get(
            jwt_settings.JTI_CLAIM
        )
    except jwt.PyJWTError:
        return False
    return (
        jti is not None
        and BlacklistedToken.objects.filter(
            token__jti=jti,
            blacklisted_at__gte=timezone.now() - VENTANA_ROTACION,
        ).exists()
    )


# Renovación por cookie que borra la sesión cuando ya no tiene arreglo. Si la
# `refresh` de la cookie no sirve (vencida, anulada, de un usuario que ya no
# existe o anterior a un cambio de contraseña), el 401 (Unauthorized) borra las
# cookies `access` y `refresh`. Sin eso quedaban en el navegador hasta vencer y
# cada carga de página repetía perfil, renovación y perfil, los tres con 401
# (Unauthorized) (issue #253).
#
# No se borran:
# - con un 403 (Forbidden) por CSRF: un pedido sin el token CSRF no puede
#   cerrar la sesión de nadie;
# - si la `refresh` vino en el cuerpo: la falla es de ese token, no de las
#   cookies;
# - si la `refresh` se anuló hace menos de `VENTANA_ROTACION`: otra pestaña
#   pudo haberla rotado recién, y borrar pisaría las cookies nuevas que esa
#   pestaña acaba de recibir (son compartidas).
#
# Comentario y no docstring: drf-spectacular usaría el docstring como
# descripción pública del endpoint en `contracts/openapi.yaml`.
class RefreshSesionView(get_refresh_view()):
    serializer_class = RefreshSesionSerializer

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        if response.status_code == 401 and not request.data.get("refresh"):
            token = request.COOKIES.get(rest_auth_settings.JWT_AUTH_REFRESH_COOKIE)
            if not token or not _anulada_hace_poco(token):
                unset_jwt_cookies(response)
        return response
