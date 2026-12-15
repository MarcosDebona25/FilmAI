"""Configuración propia y baja lógica de la cuenta (CU-007)."""

from typing import ClassVar

from django.conf import settings
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, serializers
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)

from filmai.errores.serializadores import FronteraErroresMixin
from filmai.throttles import EscrituraThrottle

from .models import EstadoCuenta, Usuario
from .perfil import bloquear_usuario, cerrar_sesion


class ConfiguracionSerializer(FronteraErroresMixin, serializers.ModelSerializer):
    idioma = serializers.ChoiceField(
        choices=settings.IDIOMAS_SOPORTADOS, required=False, allow_null=False
    )

    class Meta:
        model = Usuario
        fields = (
            "idioma",
            "perfil_publico",
            "notif_recomendaciones",
            "notif_resenas",
            "notif_novedades",
        )

    def update(self, instance, validated_data):
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        instance.save(update_fields=list(validated_data))
        return instance


class ConfiguracionLecturaSerializer(ConfiguracionSerializer):
    """Las cuentas anteriores pueden leerse con idioma nulo, sin permitir borrarlo."""

    idioma = serializers.ChoiceField(
        choices=settings.IDIOMAS_SOPORTADOS, allow_null=True, read_only=True
    )


class ConfiguracionView(GenericAPIView):
    serializer_class = ConfiguracionSerializer
    permission_classes: ClassVar[list] = [permissions.IsAuthenticated]
    # Límite común de escrituras (26/10/2026); las lecturas no cuentan.
    throttle_classes: ClassVar[list] = [EscrituraThrottle]

    @extend_schema(responses=ConfiguracionLecturaSerializer)
    def get(self, request):
        return Response(ConfiguracionLecturaSerializer(request.user).data)

    @extend_schema(responses=ConfiguracionLecturaSerializer)
    def put(self, request):
        with transaction.atomic():
            usuario = bloquear_usuario(request)
            serializer = self.get_serializer(usuario, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return Response(ConfiguracionLecturaSerializer(usuario).data)


class DesactivarCuentaView(GenericAPIView):
    serializer_class = serializers.Serializer
    permission_classes: ClassVar[list] = [permissions.IsAuthenticated]

    def post(self, request):
        with transaction.atomic():
            usuario = bloquear_usuario(request)
            usuario.estado = EstadoCuenta.BAJA
            usuario.save(update_fields=["estado"])
            # No se borra ningún dato de dominio. El estado bloquea los access;
            # la blacklist impide reutilizar refresh emitidos en otros dispositivos.
            for token in OutstandingToken.objects.filter(user=usuario).iterator():
                BlacklistedToken.objects.get_or_create(token=token)
            return cerrar_sesion(
                request,
                "Tu cuenta fue dada de baja. Tus datos se conservan.",
                "account_deactivated_successfully",
            )
