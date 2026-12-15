import logging
from datetime import date

from allauth.account import app_settings as allauth_account_settings
from allauth.account.adapter import get_adapter
from allauth.account.forms import default_token_generator
from allauth.account.utils import url_str_to_user_pk, user_pk_to_url_str
from allauth.socialaccount.helpers import complete_social_login
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.oauth2.client import OAuth2Error
from dj_rest_auth.registration.serializers import (
    RegisterSerializer as BaseRegisterSerializer,
)
from dj_rest_auth.registration.serializers import (
    SocialLoginSerializer as BaseSocialLoginSerializer,
)
from dj_rest_auth.serializers import LoginSerializer as BaseLoginSerializer
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest
from django.utils.translation import gettext as _
from requests.exceptions import HTTPError, RequestException
from rest_framework import serializers

from filmai.correos.servicio import enviar_correo
from filmai.errores.base import ExcepcionAPI
from filmai.errores.serializadores import FronteraErroresMixin
from filmai.errores.validacion import ErrorValidacion
from filmai.idioma import idioma_efectivo

from .avatares import AVATAR_ID_DEFAULT, AVATAR_IDS_VALIDOS, es_avatar_valido
from .errores import CampoNombreUsuario, FronteraUsuarioMixin
from .exceptions import (
    CuentaInactiva,
    NombreUsuarioOcupado,
    cuenta_inactiva_login,
)
from .models import EstadoCuenta, TipoGenero, Usuario
from .paises import es_pais_valido
from .passwords import guardar_contrasena
from .pendientes import liberar_pendientes_vencidas
from .validators import (
    MINIMUM_AGE,
    USERNAME_REGEX,
    es_nombre_usuario_reservado,
    validar_nombre_persona,
)

logger = logging.getLogger(__name__)

# Campos que Google no provee y debe completar un usuario nuevo
CAMPOS_FALTANTES_GOOGLE = ("nombre_usuario", "fecha_nacimiento", "genero", "pais")


def validar_pais(value):
    """El país debe ser un código ISO 3166-1 alfa-2 de la lista del contrato."""
    if not es_pais_valido(value):
        raise serializers.ValidationError(
            "Elegí un país de la lista.", code="country_invalid"
        )
    return value


class LoginSerializer(BaseLoginSerializer):
    """Login por credenciales con errores específicos para cuentas inactivas."""

    def validate(self, attrs):
        email = attrs.get("email")
        username = attrs.get("username")

        usuario = None
        if email:
            usuario = Usuario.objects.filter(correo__iexact=email).first()
        elif username:
            usuario = Usuario.objects.filter(nombre_usuario__iexact=username).first()

        # El estado solo se revela a quien conoce la contraseña (plan 3.3); con
        # una incorrecta se sigue el camino normal y responde invalid_credentials.
        if (
            usuario is not None
            and not usuario.is_active
            and usuario.check_password(attrs.get("password") or "")
        ):
            raise cuenta_inactiva_login(usuario)

        try:
            return super().validate(attrs)
        except serializers.ValidationError as error:
            if not (email or username):
                raise
            # Mismo HTTP 400 y cuerpo heredado; solo cambia el código a uno propio.
            raise ExcepcionAPI(
                "invalid_credentials", contexto="login", detalle=error.detail
            ) from error

    @staticmethod
    def validate_email_verification_status(user, email=None):
        """La activación por ``estado`` reemplaza el chequeo de allauth."""
        return None


def validar_avatar_id_api(value):
    """Valida un ``avatar_id`` recibido por la API (perfil y registro).

    Un único validador para los dos endpoints: así el registro y el perfil
    aceptan exactamente los mismos avatares y devuelven el mismo error
    (`avatar_invalid`, con la lista de ids permitidos en `allowedIds`).
    """
    if not es_avatar_valido(value):
        raise serializers.ValidationError(
            f"avatar_id inválido. Debe ser uno de: {sorted(AVATAR_IDS_VALIDOS)}",
            code="avatar_invalid",
        )
    return value


def _rechazar_reservado(nombre_usuario):
    """Nombres que se confunden con una cuenta del equipo (issue #137).

    El mensaje no dice que el nombre está reservado ni muestra la lista.
    """
    if es_nombre_usuario_reservado(nombre_usuario):
        raise serializers.ValidationError(
            "El nombre de usuario no está permitido.", code="username_not_allowed"
        )


class RegisterSerializer(FronteraUsuarioMixin, BaseRegisterSerializer):
    """Registro tradicional (CU-001) con los campos del modelo `Usuario`."""

    correo = serializers.EmailField(required=True)
    nombre_usuario = serializers.CharField(max_length=25)
    nombre = serializers.CharField(max_length=50)
    apellido = serializers.CharField(max_length=50)
    fecha_nacimiento = serializers.DateField(input_formats=["%Y-%m-%d", "%d/%m/%Y"])
    genero = serializers.ChoiceField(choices=TipoGenero.choices)
    pais = serializers.CharField(max_length=2)
    acepta_terminos = serializers.BooleanField()
    # Opcional: sin él, el modelo asigna el avatar por defecto (AVATAR_ID_DEFAULT).
    avatar_id = serializers.IntegerField(required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # FilmAI usa `nombre_usuario` y `correo`.
        self.fields.pop("username", None)
        self.fields.pop("email", None)

    def validate_correo(self, value):
        value = get_adapter().clean_email(value)
        liberar_pendientes_vencidas(correo=value)
        if Usuario.objects.filter(correo__iexact=value).exists():
            raise serializers.ValidationError(
                "El correo ya está registrado.", code="email_already_used"
            )
        return value

    def validate_nombre_usuario(self, value):
        if not USERNAME_REGEX.fullmatch(value):
            raise serializers.ValidationError(
                "Alfanumérico, 5-25 caracteres.", code="username_invalid"
            )
        _rechazar_reservado(value)
        liberar_pendientes_vencidas(nombre_usuario=value)
        if Usuario.objects.filter(nombre_usuario__iexact=value).exists():
            raise serializers.ValidationError(
                "El nombre de usuario ya está registrado.", code="username_already_used"
            )
        return value

    def validate_acepta_terminos(self, value):
        if value is not True:
            raise serializers.ValidationError(
                "Tenés que aceptar los Términos y Condiciones.",
                code="terms_not_accepted",
            )
        return value

    def validate_nombre(self, value):
        try:
            return validar_nombre_persona(value)
        except DjangoValidationError as err:
            raise ErrorValidacion.desde_django(err) from err

    def validate_apellido(self, value):
        return self.validate_nombre(value)

    def validate_pais(self, value):
        return validar_pais(value)

    def validate_avatar_id(self, value):
        return validar_avatar_id_api(value)

    def validate_fecha_nacimiento(self, value):
        hoy = date.today()
        if value > hoy:
            raise serializers.ValidationError(
                "La fecha de nacimiento no puede ser futura.",
                code="birth_date_in_future",
            )
        edad = hoy.year - value.year - ((hoy.month, hoy.day) < (value.month, value.day))
        if edad < MINIMUM_AGE:
            raise serializers.ValidationError(
                "Debés tener al menos 13 años.", code="minimum_age"
            )
        return value

    def validate(self, data):
        if data["password1"] != data["password2"]:
            raise serializers.ValidationError(
                _("The two password fields didn't match."),
                code="passwords_do_not_match",
            )
        return super().validate(data)

    def save(self, request):
        try:
            return super().save(request)
        except serializers.ValidationError as error:
            # BaseRegister vuelve a validar con el usuario construido en memoria.
            raise self.error_con_metadatos(error.detail) from error

    def get_cleaned_data(self):
        return {
            "correo": self.validated_data.get("correo", ""),
            "nombre_usuario": self.validated_data.get("nombre_usuario", ""),
            "nombre": self.validated_data.get("nombre", ""),
            "apellido": self.validated_data.get("apellido", ""),
            "fecha_nacimiento": self.validated_data.get("fecha_nacimiento"),
            "genero": self.validated_data.get("genero", TipoGenero.NO_ESPECIFICA),
            "pais": self.validated_data.get("pais", ""),
            "avatar_id": self.validated_data.get("avatar_id", AVATAR_ID_DEFAULT),
            "password1": self.validated_data.get("password1", ""),
            "password2": self.validated_data.get("password2", ""),
        }


class GoogleSocialLoginSerializer(FronteraUsuarioMixin, BaseSocialLoginSerializer):
    """Login y registro con Google mediante ``id_token``."""

    nombre_usuario = serializers.CharField(max_length=25, required=False)
    fecha_nacimiento = serializers.DateField(
        required=False, input_formats=["%Y-%m-%d", "%d/%m/%Y"]
    )
    genero = serializers.ChoiceField(choices=TipoGenero.choices, required=False)
    pais = serializers.CharField(max_length=2, required=False)
    acepta_terminos = serializers.BooleanField(required=False)
    # Opcional y solo para el alta: en el login de una cuenta existente se ignora.
    avatar_id = serializers.IntegerField(required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Solo usamos `id_token`; `code` colisionaría con el `code` del sobre de
        # errores si DRF lo rechazara (p. ej. un valor que no es texto).
        self.fields.pop("code", None)

    def campo_error(self, codigo, ruta, campo):
        if codigo == "required" and ruta[0] == "non_field_errors":
            return "id_token"
        return super().campo_error(codigo, ruta, campo)

    def validate_nombre_usuario(self, value):
        if not USERNAME_REGEX.fullmatch(value):
            raise serializers.ValidationError(
                "Alfanumérico, 5-25 caracteres.", code="username_invalid"
            )
        _rechazar_reservado(value)
        liberar_pendientes_vencidas(nombre_usuario=value)
        if Usuario.objects.filter(nombre_usuario__iexact=value).exists():
            raise serializers.ValidationError(
                "El nombre de usuario ya está registrado.", code="username_already_used"
            )
        return value

    def validate_pais(self, value):
        return validar_pais(value)

    def validate_avatar_id(self, value):
        return validar_avatar_id_api(value)

    def validate_fecha_nacimiento(self, value):
        hoy = date.today()
        if value > hoy:
            raise serializers.ValidationError(
                "La fecha de nacimiento no puede ser futura.",
                code="birth_date_in_future",
            )
        edad = hoy.year - value.year - ((hoy.month, hoy.day) < (value.month, value.day))
        if edad < MINIMUM_AGE:
            raise serializers.ValidationError(
                "Debés tener al menos 13 años.", code="minimum_age"
            )
        return value

    def validate(self, attrs):
        view = self.context.get("view")
        request = self._get_request()
        adapter_class = getattr(view, "adapter_class", None)
        if not adapter_class:
            raise serializers.ValidationError("Define adapter_class en la vista.")

        id_token = attrs.get("id_token")
        if not id_token:
            raise serializers.ValidationError(
                "Se requiere el id_token de Google.", code="required"
            )

        adapter = adapter_class(request)
        app = adapter.get_provider().app
        # allauth espera `access_token`, aun en el flujo de `id_token` de Google.
        token = adapter.parse_token({"access_token": id_token, "id_token": id_token})
        token.app = app
        # DRF ya consumió el body; el adapter recibe estos datos desde el request.
        request.google_extra = {
            campo: attrs.get(campo) for campo in CAMPOS_FALTANTES_GOOGLE
        }
        # Sin `avatar_id` el adapter deja el avatar por defecto del modelo.
        if "avatar_id" in attrs:
            request.google_extra["avatar_id"] = attrs["avatar_id"]
        try:
            login = self.get_social_login(
                adapter, app, token, response={"id_token": id_token}
            )
        except (
            DjangoPermissionDenied,
            OAuth2Error,
            HTTPError,
            RequestException,
        ) as err:
            logger.exception(
                "Google login: error al verificar el id_token (%s)", type(err).__name__
            )
            raise serializers.ValidationError(
                "No se pudo autenticar con Google.", code="google_authentication_failed"
            ) from err

        # allauth todavía no resolvió `is_existing`; consultamos el vínculo directo.
        cuenta_existente = (
            SocialAccount.objects.select_related("user")
            .filter(provider=login.account.provider, uid=login.account.uid)
            .first()
        )
        es_existente = cuenta_existente is not None

        if es_existente and not cuenta_existente.user.is_active:
            raise CuentaInactiva(cuenta_existente.user, "Tu cuenta no está activa.")

        if not es_existente:
            # Una cuenta nueva nace ACTIVA sin confirmar el correo por nuestra
            # cuenta: tiene que venir verificado por Google (26/10/2026). Se mira
            # el claim firmado del token y no `login.email_addresses`, porque
            # `VERIFIED_EMAIL: True` (settings) hace que allauth marque todo
            # correo de Google como verificado.
            datos_google = getattr(login.account, "extra_data", None) or {}
            if datos_google.get("email_verified") is not True:
                raise serializers.ValidationError(
                    "No se pudo autenticar con Google.",
                    code="google_authentication_failed",
                )
            # Google no provee estos campos obligatorios del perfil FilmAI.
            faltantes = [
                campo for campo in CAMPOS_FALTANTES_GOOGLE if not attrs.get(campo)
            ]
            if faltantes:
                raise serializers.ValidationError(
                    dict.fromkeys(
                        faltantes, "Este campo es obligatorio para completar tu cuenta."
                    ),
                    code="required",
                )
            if attrs.get("acepta_terminos") is not True:
                raise serializers.ValidationError(
                    {
                        "acepta_terminos": serializers.ErrorDetail(
                            "Tenés que aceptar los Términos y Condiciones.",
                            code="terms_not_accepted",
                        )
                    }
                )

            # Evita que allauth persista una cuenta con correo duplicado.
            if allauth_account_settings.UNIQUE_EMAIL:
                user_obj = getattr(login, "user", None) or getattr(
                    getattr(login, "account", None), "user", None
                )
                correo = getattr(user_obj, "correo", None)
                if correo:
                    liberar_pendientes_vencidas(correo=correo)
                if correo and Usuario.objects.filter(correo__iexact=correo).exists():
                    raise serializers.ValidationError(
                        "Ya existe una cuenta registrada con este correo."
                        " Iniciá sesión con tu contraseña.",
                        code="email_already_used",
                    )

        try:
            ret = complete_social_login(request, login)
        except (
            DjangoPermissionDenied,
            OAuth2Error,
            HTTPError,
            RequestException,
        ) as err:
            logger.exception(
                "Google login: error en complete_social_login (%s)",
                type(err).__name__,
            )
            raise serializers.ValidationError(
                "No se pudo autenticar con Google.", code="google_authentication_failed"
            ) from err
        if isinstance(ret, HttpResponseBadRequest):
            raise serializers.ValidationError(
                ret.content, code="google_authentication_failed"
            )

        if not login.is_existing:
            login.lookup()
            try:
                with transaction.atomic():
                    login.save(request, connect=True)
            except IntegrityError as err:
                raise serializers.ValidationError(
                    "El correo o nombre de usuario ya está registrado.",
                    code="email_or_username_already_used",
                ) from err
            self.post_signup(login, attrs)

        attrs["user"] = login.account.user
        if not attrs["user"].is_active:
            raise CuentaInactiva(attrs["user"], "Tu cuenta no está activa.")
        return attrs


class UsuarioDetallesSerializer(serializers.ModelSerializer):
    """Representación del usuario autenticado (endpoints `/api/auth/user/`).

    El serializer por defecto de dj-rest-auth usa `username`/`email`/
    `first_name`/`last_name`, que no existen en `usuarios.Usuario`.
    """

    class Meta:
        model = Usuario
        fields = (
            "pk",
            "correo",
            "nombre_usuario",
            "nombre",
            "apellido",
            "fecha_nacimiento",
            "genero",
            "estado",
            "avatar_id",
            "fecha_registro",
            "idioma",
        )
        read_only_fields = fields


class EnlaceRestablecimientoInvalido(Exception):
    """Señala un ``uid`` o token de restablecimiento inválido o vencido."""


class RecuperarContrasenaSerializer(FronteraErroresMixin, serializers.Serializer):
    """Solicitud de restablecimiento sin revelar si un correo está registrado."""

    email = serializers.EmailField()

    def save(self):
        usuario = Usuario.objects.filter(
            correo__iexact=self.validated_data["email"].strip(),
            estado=EstadoCuenta.ACTIVA,
        ).first()
        if usuario is None:
            return None

        uid = user_pk_to_url_str(usuario)
        token = default_token_generator.make_token(usuario)
        reset_url = f"{settings.FRONTEND_URL}/reset-password/{uid}/{token}/"
        contexto = {"user": usuario, "reset_url": reset_url}

        try:
            enviar_correo(
                "restablecer_contrasena",
                usuario.correo,
                contexto,
                idioma_efectivo(self.context.get("request"), usuario),
            )
        except Exception:
            # Mantiene la misma respuesta para no revelar la existencia de la cuenta.
            # El pk y no el correo: los logs no llevan datos personales.
            logger.exception(
                "Error enviando email de restablecimiento (usuario %s)", usuario.pk
            )
            return None
        return usuario


class RestablecerContrasenaSerializer(FronteraErroresMixin, serializers.Serializer):
    """Valida el enlace y persiste la nueva contraseña."""

    password1 = serializers.CharField(trim_whitespace=False, write_only=True)
    password2 = serializers.CharField(trim_whitespace=False, write_only=True)
    uid = serializers.CharField()
    token = serializers.CharField()

    def validate(self, attrs):
        if attrs["password1"] != attrs["password2"]:
            raise serializers.ValidationError(
                {"password2": ["Las contraseñas no coinciden."]},
                code="passwords_do_not_match",
            )

        try:
            self.usuario = Usuario.objects.get(pk=url_str_to_user_pk(attrs["uid"]))
        except (TypeError, ValueError, OverflowError, Usuario.DoesNotExist) as err:
            raise EnlaceRestablecimientoInvalido from err

        # No distingue un token vencido de uno manipulado.
        if not self.usuario.is_active or not default_token_generator.check_token(
            self.usuario, attrs["token"]
        ):
            raise EnlaceRestablecimientoInvalido

        try:
            validate_password(attrs["password1"], user=self.usuario)
        except DjangoValidationError as err:
            raise serializers.ValidationError(
                {"password1": ErrorValidacion.desde_django(err).detail}
            ) from err

        return attrs

    def save(self):
        with transaction.atomic():
            self.usuario = Usuario.objects.select_for_update().get(pk=self.usuario.pk)
            # Revalidar bajo bloqueo evita consumir dos veces el mismo enlace.
            if not self.usuario.is_active or not default_token_generator.check_token(
                self.usuario, self.validated_data["token"]
            ):
                raise EnlaceRestablecimientoInvalido
            guardar_contrasena(
                self.usuario,
                self.validated_data["password1"],
                self.context.get("request"),
            )
        return self.usuario


class UsuarioPerfilSerializer(FronteraUsuarioMixin, serializers.ModelSerializer):
    """CU-006: solo nombre, apellido, nombre de usuario y avatar editables."""

    tiene_contrasena_local = serializers.SerializerMethodField()
    nombre_usuario = CampoNombreUsuario(USERNAME_REGEX, max_length=25)

    class Meta:
        model = Usuario
        fields = (
            "pk",
            "correo",
            "nombre_usuario",
            "nombre",
            "apellido",
            "fecha_nacimiento",
            "genero",
            "pais",
            "avatar_id",
            "estado",
            "fecha_registro",
            "idioma",
            "tiene_contrasena_local",
        )
        read_only_fields = (
            "pk",
            "correo",
            "fecha_nacimiento",
            "genero",
            "estado",
            "fecha_registro",
            "idioma",
        )

    def get_tiene_contrasena_local(self, usuario):
        return usuario.has_usable_password()

    def validate_nombre_usuario(self, value):
        # Quien ya lo tenía antes de la regla (28/10/2026) puede conservarlo.
        if value.lower() != self.instance.nombre_usuario.lower():
            _rechazar_reservado(value)
            liberar_pendientes_vencidas(nombre_usuario=value)
        if (
            Usuario.objects.filter(nombre_usuario__iexact=value)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise NombreUsuarioOcupado()
        return value

    def validate_nombre(self, value):
        try:
            return validar_nombre_persona(value)
        except DjangoValidationError as err:
            raise ErrorValidacion.desde_django(err) from err

    def validate_apellido(self, value):
        return self.validate_nombre(value)

    def validate_pais(self, value):
        return validar_pais(value)

    def update(self, instance, validated_data):
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        instance.save(update_fields=list(validated_data))
        return instance

    def validate_avatar_id(self, value):
        """Valida que avatar_id sea uno de los avatares disponibles."""
        return validar_avatar_id_api(value)

    def validate_fecha_nacimiento(self, value):
        """Valida que la fecha de nacimiento no sea futura y el usuario tenga al menos 13 años."""
        hoy = date.today()
        if value > hoy:
            raise serializers.ValidationError(
                "La fecha de nacimiento no puede ser futura.",
                code="birth_date_in_future",
            )
        edad = hoy.year - value.year - ((hoy.month, hoy.day) < (value.month, value.day))
        if edad < MINIMUM_AGE:
            raise serializers.ValidationError(
                "Debés tener al menos 13 años.", code="minimum_age"
            )
        return value
