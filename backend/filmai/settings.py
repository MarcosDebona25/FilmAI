"""Configuración de Django para FilmAI.

Los valores salen del entorno (`.env`) con python-decouple. Los secretos no tienen
valor por defecto; el resto sí, y se pisan desde el `.env` (ver `.env.example`).
"""

import sys
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote, urlsplit

from celery.schedules import crontab
from decouple import config
from django.core.exceptions import ImproperlyConfigured

from filmai.email_validation import validar_configuracion_email

BASE_DIR = Path(__file__).resolve().parent.parent


SECRET_KEY = config("SECRET_KEY")

DEBUG = config("DEBUG", default=False, cast=bool)
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="").split(",")


# --- TMDB ---
TMDB_API_KEY = config("TMDB_API_KEY", default="")
TMDB_API_BASE_URL = config("TMDB_API_BASE_URL", default="https://api.themoviedb.org/3")
TMDB_TIMEOUT = config("TMDB_TIMEOUT", default=5, cast=float)
# Cuenta llamadas reales a TMDB, no pedidos: lo que sale de la caché no suma
# (`catalogo/presupuesto.py`).
TMDB_LLAMADAS_POR_IP_POR_MINUTO = 300

# --- Chatbot: proveedores ---
# Ollama genera los vectores de la búsqueda semántica.
OLLAMA_URL = config("OLLAMA_URL", default="http://host.docker.internal:11435")
# Cuánto queda el modelo en memoria sin uso. Tiene que ser una duración
# (`-1m` = nunca se descarga): Ollama rechaza `-1`.
OLLAMA_KEEP_ALIVE = config("OLLAMA_KEEP_ALIVE", default="30m")
# `tipo` es el formato de la API, no la empresa. Es una lista para poder sumar
# un proveedor de respaldo (`chatbot/llm.py`).
LLM_PROVEEDORES = [
    {
        "tipo": config("LLM_PROVIDER", default="openai_compatible"),
        "base_url": config("LLM_BASE_URL", default="https://api.deepseek.com"),
        "modelo": config("LLM_MODEL", default="deepseek-flash"),
        "api_key": config("LLM_API_KEY", default=""),
        "thinking": config("LLM_THINKING", default=False, cast=bool),
    }
]

# --- Chatbot: límites de un turno ---
# Plazo total del turno (modelo y tools); lo reparte `chatbot/plazo.py`.
LLM_TIMEOUT_SECONDS = config("LLM_TIMEOUT_SECONDS", default=25, cast=int)
# TMDB dentro del chat: más corto que `TMDB_TIMEOUT` y con un solo reintento,
# para que un TMDB caído no se coma el turno entero (`catalogo/plazo.py`).
CHAT_TMDB_TIMEOUT = config("CHAT_TMDB_TIMEOUT", default=3, cast=float)
CHAT_TMDB_REINTENTOS = config("CHAT_TMDB_REINTENTOS", default=1, cast=int)
# Minutos de silencio que cortan una sesión: al modelo solo le llega el
# historial posterior al último hueco mayor a esto.
CHAT_VENTANA_SESION_MINUTOS = config(
    "CHAT_VENTANA_SESION_MINUTOS", default=45, cast=int
)
# Nota mínima de TMDB al recomendar, si el usuario no pidió otra. Vacía: sin piso.
CHAT_PISO_NOTA = config(
    "CHAT_PISO_NOTA", default="6", cast=lambda v: float(v) if v else None
)
# Mensajes por usuario y por hora; el siguiente recibe 429 (Too Many Requests).
CHAT_MENSAJES_POR_HORA = config("CHAT_MENSAJES_POR_HORA", default=20, cast=int)


INSTALLED_APPS = [
    # Primero: reemplaza `runserver` por uno ASGI, que necesita el stream del chat.
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    # Búsquedas sin acentos (`__unaccent`).
    "django.contrib.postgres",
    # Terceros
    "rest_framework",
    "drf_spectacular",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "dj_rest_auth",
    "dj_rest_auth.registration",
    # Apps de FilmAI
    "usuarios",
    "catalogo",
    "listas",
    "chatbot",
    # Solo aporta comandos de gestión (exportar_contrato).
    "filmai",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

APPEND_SLASH = True

ROOT_URLCONF = "filmai.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "filmai.wsgi.application"
ASGI_APPLICATION = "filmai.asgi.application"


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": config("POSTGRES_DB"),
        "USER": config("POSTGRES_USER"),
        "PASSWORD": config("POSTGRES_PASSWORD"),
        "HOST": config("DATABASE_HOST", default="db"),
        "PORT": "5432",
    }
}


AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
    {
        "NAME": "usuarios.validators.ComplejidadContrasenaValidator",
    },
]

PASSWORD_RESET_TIMEOUT = 60 * 60


# --- Idioma y zona horaria ---
LANGUAGE_CODE = "es-ar"
IDIOMAS_SOPORTADOS = ("en", "es")
IDIOMA_POR_DEFECTO = "en"
IDIOMAS_TMDB = {"en": "en-US", "es": "es-MX"}
TIME_ZONE = "America/Argentina/Buenos_Aires"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "usuarios.Usuario"


# --- Django REST Framework ---
# Proxies de confianza delante de Django (nginx, balanceador). DRF lo usa para
# saber qué IP de `X-Forwarded-For` es la del cliente:
#   - 0 (desarrollo, sin proxy): usa la IP de la conexión e ignora el header.
#   - N: toma la N-ésima IP desde la derecha.
# Si es menor que los proxies reales, todos comparten la IP del proxy y los
# límites por IP bloquean a todos juntos; si es mayor, el cliente falsea el
# header y los esquiva. Por eso es obligatorio con DEBUG=False.
_num_proxies = config("NUM_PROXIES", default="").strip()
if not _num_proxies:
    if not DEBUG:
        raise ImproperlyConfigured(
            "Definí NUM_PROXIES en el entorno (DEBUG=False): la cantidad de "
            "proxies de confianza delante de Django (0 si no hay ninguno, 1 con "
            "un solo balanceador o nginx). Ver el comentario en REST_FRAMEWORK."
        )
    _num_proxies = "0"
NUM_PROXIES = int(_num_proxies)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "dj_rest_auth.jwt_auth.JWTCookieAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "EXCEPTION_HANDLER": "filmai.exceptions.filmai_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Fijadas en usuarios/test_seguridad_throttles.py.
    "DEFAULT_THROTTLE_RATES": {
        "recuperar_contrasena": "1/min",
        "recuperar_contrasena_email": "5/day",
        "recuperar_contrasena_ip": "10/hour",
        "restablecer_contrasena": "5/min",
        "username_disponible": "30/min",
        "catalogo": "60/min",
        # Las sugerencias del buscador van por tecla: cupo propio, más holgado.
        "sugerencias": "120/min",
        # Escrituras de reseñas, listas y perfil, por usuario.
        "escritura": "60/min",
        # Login: por cuenta (adivinar contraseñas) y por IP (probar cuentas).
        "login_cuenta": "10/min",
        "login_ip": "30/min",
        "google_ip": "30/min",
        # Registro y reenvío mandan correos: topes por destinatario y por IP,
        # nunca uno global, que cualquiera agotaría para bloquear a todos.
        "registro_correo": "5/hour",
        "registro_ip": "10/hour",
        "reenvio_correo": "3/hour",
        "reenvio_enfriamiento": "1/min",
        "reenvio_ip": "10/hour",
    },
    "NUM_PROXIES": NUM_PROXIES,
}

# Valida el formato de los errores en toda respuesta de la suite.
TEST_RUNNER = "filmai.pruebas.EjecutorConSobre"

SPECTACULAR_SETTINGS = {
    "TITLE": "FilmAI API",
    "DESCRIPTION": "API del backend de FilmAI.",
    "VERSION": "1.0.0",
    # Los dos campos se llaman `estado`: sin nombres fijos, el contrato
    # generaría uno con hash (`Estado199Enum`).
    "ENUM_NAME_OVERRIDES": {
        "EstadoEnum": "usuarios.models.EstadoCuenta",
        "EstadoListaEnum": "listas.serializers.ESTADOS_DE_LISTA",
    },
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "filmai.errores.openapi.agregar_sobre_de_errores",
    ],
}

CORS_ALLOWED_ORIGINS = config(
    "CORS_ALLOWED_ORIGINS",
    default="http://localhost:3000",
).split(",")

CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS


# --- Autenticación: django-allauth + dj-rest-auth + JWT ---
SITE_ID = 1

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]
# Solo en `manage.py test`: MD5 acelera la suite y las tareas de Celery corren
# en el acto, sin Redis. Se mira el subcomando, no cualquier argumento, para no
# guardar MD5 en una base real (`test_seguridad_infra.py`).
if sys.argv[1:2] == ["test"]:
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    CELERY_TASK_ALWAYS_EAGER = True

# --- Correo ---
EMAIL_BACKEND = config("EMAIL_BACKEND", default="")
if not EMAIL_BACKEND:
    if DEBUG:
        EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    else:
        raise ImproperlyConfigured(
            "EMAIL_BACKEND es obligatorio en producción (DEBUG=False). "
            "Configurá filmai.email_backends.ResendBackend, BrevoBackend o "
            "RespaldoBackend (Resend con Brevo de respaldo), u otro backend real."
        )
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="") or "noreply@filmai.com"
RESEND_API_KEY = config("RESEND_API_KEY", default="")
# Los `*_TEST_RECIPIENT` son solo para desarrollo: todo va a esa dirección.
RESEND_TEST_RECIPIENT = config("RESEND_TEST_RECIPIENT", default="")
# Brevo, respaldo de Resend. No puede enviar como onboarding@resend.dev.
BREVO_API_KEY = config("BREVO_API_KEY", default="")
BREVO_FROM_EMAIL = config("BREVO_FROM_EMAIL", default="")
BREVO_TEST_RECIPIENT = config("BREVO_TEST_RECIPIENT", default="")

validar_configuracion_email(
    debug=DEBUG,
    email_backend=EMAIL_BACKEND,
    resend_api_key=RESEND_API_KEY,
    resend_test_recipient=RESEND_TEST_RECIPIENT,
    brevo_api_key=BREVO_API_KEY,
    brevo_from_email=BREVO_FROM_EMAIL,
    brevo_test_recipient=BREVO_TEST_RECIPIENT,
    default_from_email=DEFAULT_FROM_EMAIL,
)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
        },
    },
    "loggers": {
        "filmai.email_backends": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "catalogo.services.semantica": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "chatbot.orquestador": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "chatbot.tools": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        # En INFO, httpx registra cada URL, y la de TMDB lleva la clave en la query.
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
        "usuarios": {
            "handlers": ["console"],
            "level": "DEBUG" if DEBUG else "INFO",
            "propagate": False,
        },
    },
}

FRONTEND_URL = config("FRONTEND_URL", default="http://localhost:3000")

# Vacía: el logo sale de `FRONTEND_URL`. En desarrollo Gmail no ve localhost,
# así que se usa una URL pública (ver `.env.example`).
CORREOS_URL_LOGO = config("CORREOS_URL_LOGO", default="")

# --- Redis ---
# Con solo `REDIS_PASSWORD` se arman las tres URLs; cada una se puede pisar.
# Bases lógicas: 0 caché, 1 broker de Celery, 2 resultados.
REDIS_PASSWORD = config("REDIS_PASSWORD", default="")


def _redis_url(db):
    acceso = f":{quote(REDIS_PASSWORD, safe='')}@" if REDIS_PASSWORD else ""
    return f"redis://{acceso}redis:6379/{db}"


REDIS_URL = config("REDIS_URL", default=_redis_url(0))
if DEBUG:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            # JSON en vez de pickle: ver filmai/cache.py.
            "OPTIONS": {"serializer": "filmai.cache.JSONRedisSerializer"},
        }
    }

# --- Celery ---
CELERY_BROKER_URL = config("CELERY_BROKER_URL", default=_redis_url(1))
CELERY_RESULT_BACKEND = config("CELERY_RESULT_BACKEND", default=_redis_url(2))
if not DEBUG:
    for _nombre, _url in (
        ("REDIS_URL", REDIS_URL),
        ("CELERY_BROKER_URL", CELERY_BROKER_URL),
        ("CELERY_RESULT_BACKEND", CELERY_RESULT_BACKEND),
    ):
        if not urlsplit(_url).password:
            raise ImproperlyConfigured(
                f"{_nombre} debe incluir la contraseña de Redis en producción "
                "(DEBUG=False). Definí REDIS_PASSWORD y borrá esa variable del "
                "entorno para que se arme sola, o escribí la URL completa con la "
                "contraseña (redis://:<password>@redis:6379/N)."
            )
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
# Si el worker arranca antes que Redis, reintenta en vez de morir.
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
# Sin esto, encolar una tarea con Redis colgado deja el pedido HTTP esperando
# minutos: 2 s por intento y 2 s en total.
CELERY_BROKER_TRANSPORT_OPTIONS = {
    "socket_connect_timeout": 2,
    "connect_retries_timeout": 2,
}

# --- Celery Beat (tareas nocturnas) ---
# Sin esto, `crontab(hour=3)` serían las 3 AM UTC.
CELERY_TIMEZONE = TIME_ZONE
# Embeddings pendientes que reencola cada corrida del backfill.
CELERY_BACKFILL_LIMIT = 100
# TMDB no deja guardar su contenido más de 180 días sin refrescarlo: el catálogo
# rota cada 150 y quedan 30 de margen. El techo limita las filas por noche.
DIAS_REFRESCO_TMDB = 150
CELERY_REFRESCO_TECHO = 1000
# Pasados estos días, las tarjetas del chat (contenido de TMDB) se recortan a
# `{id_tmdb, tipo}`.
DIAS_DE_TARJETAS = 180
# El orden de las horas importa: sync (3:00) → refresco (3:30) → backfill de
# embeddings (4:00) → recorte de tarjetas (4:30) → cuentas sin confirmar (5:00).
CELERY_BEAT_SCHEDULE = {
    "sync-catalogo-diaria": {
        "task": "catalogo.sync_catalogo_diaria",
        "schedule": crontab(hour=3, minute=0),
    },
    "refrescar-vencidos": {
        "task": "catalogo.refrescar_vencidos",
        "schedule": crontab(hour=3, minute=30),
    },
    "recortar-tarjetas": {
        "task": "chatbot.recortar_tarjetas",
        "schedule": crontab(hour=4, minute=30),
    },
    "backfill-embeddings": {
        "task": "catalogo.backfill_embeddings",
        "schedule": crontab(hour=4, minute=0),
    },
    "limpiar-pendientes-vencidas": {
        "task": "usuarios.limpiar_pendientes_vencidas",
        "schedule": crontab(hour=5, minute=0),
    },
}

# --- django-allauth ---
ACCOUNT_ADAPTER = "usuarios.adapter.UsuarioAccountAdapter"
SOCIALACCOUNT_ADAPTER = "usuarios.adapter.UsuarioSocialAccountAdapter"

ACCOUNT_USER_MODEL_USERNAME_FIELD = "nombre_usuario"
ACCOUNT_USER_MODEL_EMAIL_FIELD = "correo"
ACCOUNT_LOGIN_METHODS = {"username", "email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "username*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"

# allauth solo acepta días enteros.
ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = 1
ACCOUNT_EMAIL_SUBJECT_PREFIX = ""

# Google ya verifica el correo: no se manda confirmación.
SOCIALACCOUNT_EMAIL_REQUIRED = True
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"
SOCIALACCOUNT_AUTO_SIGNUP = True

SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APPS": [
            {
                "client_id": config("GOOGLE_CLIENT_ID", default="") or "",
                "secret": config("GOOGLE_CLIENT_SECRET", default="") or "",
                "key": "",
            }
        ],
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
        "VERIFIED_EMAIL": True,
    }
}

# --- dj-rest-auth + JWT ---
REST_AUTH = {
    "USE_JWT": True,
    "TOKEN_MODEL": None,
    "JWT_AUTH_COOKIE": "access",
    "JWT_AUTH_REFRESH_COOKIE": "refresh",
    "JWT_AUTH_HTTPONLY": True,
    "JWT_AUTH_SAMESITE": "Lax",
    "JWT_AUTH_SECURE": config("JWT_AUTH_SECURE", default="True", cast=bool),
    # Con la cookie httpOnly, las mutaciones exigen el header `X-CSRFToken`.
    "JWT_AUTH_COOKIE_USE_CSRF": True,
    "REGISTER_SERIALIZER": "usuarios.serializers.RegisterSerializer",
    "LOGIN_SERIALIZER": "usuarios.serializers.LoginSerializer",
    "USER_DETAILS_SERIALIZER": "usuarios.serializers.UsuarioDetallesSerializer",
    # Solo JWT: sin esto, cada login abría además una sesión válida en `/admin/`.
    "SESSION_LOGIN": False,
}

_JWT_ACCESS_MINUTES = (
    config("JWT_ACCESS_TOKEN_LIFETIME_MINUTES", default="480") or "480"
)
_JWT_REFRESH_DAYS = config("JWT_REFRESH_TOKEN_LIFETIME_DAYS", default="7") or "7"

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(_JWT_ACCESS_MINUTES)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(_JWT_REFRESH_DAYS)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    # Tolera saltos del reloj (WSL2): sin esto, un token recién emitido puede
    # rechazarse.
    "LEEWAY": timedelta(seconds=10),
    # Rechaza los JWT que no traen el claim de revocación.
    "CHECK_REVOKE_TOKEN": True,
}
