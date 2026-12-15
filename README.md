# FilmAI

**Plataforma Web de Reseñas Cinematográficas con Recomendaciones Inteligentes**

Proyecto correspondiente a la materia **Seminario Integrador** de la carrera **Analista Universitario en Sistemas de Información** (UTN-FRSF).

---

## Problemática

La sobreabundancia de contenido audiovisual disponible en plataformas de streaming genera una paradoja de elección: cuanto más material existe, más tiempo invierten los usuarios en decidir qué ver. Las recomendaciones genéricas, basadas únicamente en popularidad o en un historial de visualización superficial, rara vez capturan los matices de las preferencias individuales. A esto se suma la ausencia de un espacio personal donde cada usuario pueda gestionar su recorrido cinematográfico de forma integral: explorar opciones, organizar listas, consultar detalles de películas y series, y registrar opiniones o reseñas en un solo lugar.

FilmAI aborda esta problemática combinando un catálogo actualizado de películas y series con herramientas de gestión personal y un motor de recomendación inteligente. El sistema ofrece un entorno donde cada usuario puede desarrollar su perfil cinematográfico —explorando el catálogo, creando listas temáticas, calificando producciones y escribiendo reseñas— mientras recibe sugerencias contextuales a través de un chatbot basado en inteligencia artificial que analiza su historial, calificaciones y preferencias reales, en lugar de depender únicamente del razonamiento genérico de un modelo de lenguaje.

---

## Objetivos

### Objetivo general

Desarrollar una aplicación web integral que permita gestionar, calificar y explorar películas y series, integrando un chatbot basado en IA para mejorar la experiencia del usuario en base a consultas que este puede realizarle.

### Objetivos específicos

- Implementar un sistema completo de registro, autenticación y gestión de perfiles de usuario.
- Integrar el sistema con The Movie Database (TMDB) para mantener un catálogo actualizado con información detallada de cada producción.
- Desarrollar un sistema de calificación por estrellas (escala 1 a 10), reseñas textuales y listas personalizadas (favoritos, pendientes, viendo, vistas y listas definidas por el usuario).
- Implementar un chatbot basado en modelos de lenguaje (LLM) que analice preferencias, historial y perfil del usuario para generar recomendaciones contextuales.

---

## Funcionalidades principales

### Catálogo y descubrimiento

- Catálogo unificado de películas y series sincronizado con TMDB.
- Página de inicio con filas de descubrimiento: recomendaciones personalizadas, tendencias semanales y novedades.
- Búsqueda por texto con filtros por tipo (película/serie), género, año y calificación mínima.
- Ficha de detalle con sinopsis, reparto, géneros y calificación promedio de la comunidad.

### Reseñas y calificaciones

- Calificación en escala numérica de 1 a 10 con widget interactivo de estrellas.
- Reseñas textuales opcionales (hasta 1000 caracteres) asociadas a cada calificación.
- Edición y eliminación de reseñas propias desde la ficha de detalle o desde la sección "Calificaciones y reseñas".

### Listas personalizadas

- Cuatro listas predeterminadas por usuario: Favoritos, Pendientes, Viendo y Vistas.
- Listas personalizadas con nombres definidos por el usuario, reordenables y gestionables mediante modales dedicados.
- Acciones directas desde la ficha de detalle: Favoritos como interruptor y un botón de estado único (Pendientes, Viendo, Vistas) que mueve la producción de una lista a otra; agregar o quitar de las listas personalizadas.

### Chatbot inteligente

- Accesible desde un botón flotante (FAB) en todas las pantallas de la aplicación.
- Procesa consultas en lenguaje natural y genera recomendaciones basadas en el historial, calificaciones y preferencias del usuario.
- Los datos sensibles (email, nombre, apellido) se anonimizan antes de ser enviados al proveedor del LLM.
- Soporte para cancelación de solicitudes en curso.

### Perfil y configuración

- Edición inline del perfil: nombre, apellido, nombre de usuario, avatar y contraseña.
- Selección de avatar desde una galería ampliable de opciones predefinidas, sin subida de fotos propias.
- Configuración: idioma, privacidad del perfil y notificaciones (la app es solo oscura).
- Baja de cuenta con eliminación lógica (soft delete).

---

## Arquitectura y tecnologías

### Stack tecnológico

| Capa                  | Tecnología                                                                                                                                           |
| --------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Backend**           | Python 3.12, Django 5.x, Django REST Framework                                                                                                       |
| **Frontend**          | Next.js 15 (App Router), Tailwind CSS v4, Shadcn/ui                                                                                                  |
| **Base de datos**     | PostgreSQL 16 con pgvector (imagen `pgvector/pgvector:pg16-bookworm`)                                                                                |
| **Caché y colas**     | Redis (DB 0: caché de TMDB · DB 1: broker de Celery · DB 2: resultados)                                                                              |
| **Tareas asíncronas** | Celery (worker + Beat, cinco tareas nocturnas en hora de Argentina; ver abajo). El worker también envía los correos de cuenta                        |
| **Embeddings**        | pgvector sobre PostgreSQL + Ollama (bge-m3), generación asíncrona vía Celery, con backfill nocturno                                                  |
| **Infraestructura**   | Docker, docker-compose (6 servicios por defecto: backend, frontend, PostgreSQL, Redis, celery-worker, celery-beat; Ollama va en perfiles opcionales) |
| **Autenticación**     | JWT en cookies (access: 8 h desde emisión; refresh: 7 días), Google OAuth 2.0, bcrypt                                                                |

### APIs externas

| Proveedor          | Propósito                                                            |
| ------------------ | -------------------------------------------------------------------- |
| **TMDB API**       | Catálogo de películas y series, búsqueda, tendencias, metadatos      |
| **LLM API**        | Procesamiento de lenguaje natural para el chatbot de recomendaciones |
| **Ollama**         | Vectores de la búsqueda semántica (modelo bge-m3), local             |
| **Resend / Brevo** | Envío de correos de cuenta (Brevo como respaldo)                     |

### Modelo de datos

El dominio se compone de las siguientes entidades principales y sus relaciones:

```mermaid
erDiagram
    Usuario ||--o{ Calificacion : "califica"
    Usuario ||--|{ Lista : "posee (4+)"
    Usuario ||--|{ Chat : "tiene"
    Calificacion }o--|| ProduccionAudiovisual : "sobre"
    Calificacion ||--o| Resena : "tiene"
    Lista }o--|{ ProduccionAudiovisual : "contiene (vía Tiene)"
    Chat ||--|{ Mensaje : "contiene"
    ProduccionAudiovisual ||--o| ProduccionEmbedding : "embedding 1:1"
    ProduccionAudiovisual ||--o{ ProduccionTraduccion : "traducciones"

    Usuario {
        int id PK
        string nombre_usuario UK
        string correo UK
        string contrasena
        string nombre
        string apellido
        date fecha_nacimiento
        enum genero "masculino | femenino | no_especifica"
        string pais "ISO 3166-1 alfa-2"
        enum estado "pendiente | activa | baja"
        date fecha_registro
        datetime fecha_aceptacion_terminos "null en cuentas anteriores"
        int avatar_id
        string idioma "en | es | null"
        bool perfil_publico
        bool notif_recomendaciones
        bool notif_resenas
        bool notif_novedades
    }

    ProduccionAudiovisual {
        int id PK
        int id_tmdb
        enum tipo "pelicula | serie"
        string titulo
        string poster
        string sinopsis
        date fecha_lanzamiento
        array reparto
        array directores
        string estatus
        array generos
        array generos_ids "ids de género de TMDB"
        array keywords
        float calificacion_promedio
        int cantidad_temporadas
        int cantidad_episodios
        int duracion
        datetime fecha_enriquecimiento "null = nunca enriquecida"
        bool disponible_en_tmdb "false = lápida (#180)"
        date fecha_404 "primer 404 (Not Found) de TMDB"
    }

    ProduccionTraduccion {
        int id PK
        string idioma
        string titulo
        string sinopsis
        string poster
        int id_produccion FK "UK con idioma"
    }

    Calificacion {
        int id PK
        int valor "1-10"
        date fecha
        bool activa
        int id_usuario FK
        int id_produccion FK
    }

    Resena {
        int id PK
        string texto "max 1000 chars"
        date fecha
        bool activa
        int id_calificacion FK
    }

    Lista {
        int id PK
        string nombre
        enum clave "favoritos | pendientes | viendo | vistas | null"
        enum tipo "predeterminada | personalizada"
        bool activa
        int orden "posición de las personalizadas"
        int id_usuario FK
    }

    Chat {
        int id PK
        string titulo
        jsonb contexto
        date fecha
        bool activo
        int id_usuario FK
    }

    Mensaje {
        int id PK
        string texto
        enum autor "usuario | chatbot"
        jsonb tarjetas "hasta 3 tarjetas del bot"
        datetime fecha_hora
        int id_chat FK
    }

    ProduccionEmbedding {
        int id PK
        vector vector_1024 "pgvector"
        string source_hash
        string model_version
        enum estado "pending | processing | ready | failed"
        datetime fecha_creacion
        datetime fecha_actualizacion
        int id_produccion FK
    }
```

**Descripción de las entidades:**

- **Usuario**: entidad única de identidad y preferencias. Rol administrador gestionado vía flags `is_staff`/`is_superuser` del Django Admin nativo.
- **ProducciónAudiovisual**: entidad unificada para películas y series, diferenciadas por un atributo `tipo`. Catálogo global materializado progresivamente desde TMDB. Si TMDB deja de tener un título que alguien usa (lo calificó, reseñó o listó), la fila queda como lápida (`disponible_en_tmdb = false`, solo `id_tmdb` y `tipo`).
- **ProducciónTraducción**: título, sinopsis y póster de una producción en un idioma distinto del canónico (inglés); una fila por producción e idioma.
- **Calificación**: valor numérico (1-10) emitido por un usuario sobre una producción. Restricción de unicidad por par (usuario, producción).
- **Reseña**: texto opcional vinculado uno a uno con una calificación.
- **Lista**: colecciones de producciones asociadas a un usuario. Las cuatro predeterminadas (Favoritos, Pendientes, Viendo y Vistas) llevan una `clave` fija y no se eliminan; las personalizadas no tienen clave y se reordenan con `orden`. La tabla intermedia **Tiene** registra la fecha de agregado.
- **Chat**: conversación asociada a un usuario, con contexto persistente en formato JSONB.
- **Mensaje**: unidad de diálogo dentro de un chat, con indicación de autor (usuario o chatbot). En las respuestas del bot, `tarjetas` guarda las producciones mostradas; pasados 180 días un job nocturno las recorta a `{id_tmdb, tipo}` y el historial las reconstruye desde el catálogo.
- **ProducciónEmbedding**: relación 1:1 con `ProducciónAudiovisual` + vector pgvector(1024) + índice HNSW. Los vectores reales los genera Ollama (bge-m3) de forma asíncrona vía Celery; el backfill nocturno recupera los que fallaron. Alimenta la búsqueda semántica del chatbot.

---

## Ejecución del proyecto

### Arranque rápido (cada vez)

```bash
docker compose up --build   # primera vez, o tras cambios en los Dockerfiles
docker compose up           # levantamiento rápido sin rebuild
docker compose down         # detener (conserva la base de datos y Redis)
```

### URLs

| Servicio                | URL                                       |
| ----------------------- | ----------------------------------------- |
| Frontend (Next.js)      | http://localhost:3000                     |
| Backend (Django)        | http://localhost:8000                     |
| Admin de Django         | http://localhost:8000/admin/              |
| Swagger UI (staff)      | http://localhost:8000/api/docs/           |
| Esquema OpenAPI (staff) | http://localhost:8000/api/schema/         |
| PostgreSQL              | `localhost:5432` (db `filmai_dev`)        |
| Redis                   | `localhost:6379` (exige `REDIS_PASSWORD`) |

PostgreSQL y Redis solo escuchan en `127.0.0.1`: se conectan desde tu propia máquina (DBeaver, `psql`), pero no desde otra máquina ni desde una VM de la red. Redis pide la contraseña de `REDIS_PASSWORD` (por ejemplo, `redis-cli -a "$REDIS_PASSWORD"`).

### Comandos útiles

```bash
docker compose ps                     # estado de los 6 servicios por defecto
docker compose logs -f celery-worker  # seguir los logs del worker de Celery
docker compose restart celery-worker  # solo si el auto-reload falla (ver nota abajo)
docker compose logs -f celery-beat    # ver cuándo dispara cada tarea programada
docker compose restart celery-beat    # tras cambiar CELERY_BEAT_SCHEDULE en settings.py
docker compose logs -f backend  # seguir los logs de Django
docker compose logs -f frontend # seguir los logs de Next.js
docker compose down -v          # detener y borrar BD + Redis (datos)
```

> **⚠️ Si editás una tarea de Celery y el worker no se reinició, sigue
> corriendo la versión vieja sin avisarte.** No hay error, no hay log: el
> código que ves en el editor y el que ejecuta el worker son distintos.
>
> Agregar o renombrar una tarea sí avisa (el worker rechaza el mensaje con
> `KeyError: 'catalogo.generar_embedding'`). **Editar el cuerpo de una tarea
> existente no avisa nada.** Ese es el caso que hace perder horas.

Celery, a diferencia del `runserver` de Django, no recarga código por su
cuenta. Por eso el servicio `celery-worker` corre envuelto en
`watchmedo auto-restart`, que lo reinicia al guardar cualquier `.py`. Si
alguna vez el auto-reload no se dispara, reiniciá el worker a mano con
`docker compose restart celery-worker`.

### Tareas programadas (Celery Beat)

Beat dispara cinco tareas por noche, en hora de Argentina (`CELERY_BEAT_SCHEDULE` en `backend/filmai/settings.py`):

| Hora  | Tarea                                  | Qué hace                                                                                                      |
| ----- | -------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| 03:00 | `catalogo.sync_catalogo_diaria`        | Sincroniza el catálogo con TMDB (listados y lo que TMDB reporta como cambiado)                                |
| 03:30 | `catalogo.refrescar_vencidos`          | Refresca lo que lleva más de 150 días sin actualizarse (TMDB no permite guardarlo más de 180) y marca lápidas |
| 04:00 | `catalogo.backfill_embeddings`         | Reencola los embeddings pendientes o fallidos (tope de 100 por corrida)                                       |
| 04:30 | `chatbot.recortar_tarjetas`            | Recorta a `{id_tmdb, tipo}` las tarjetas de mensajes con más de 180 días                                      |
| 05:00 | `usuarios.limpiar_pendientes_vencidas` | Borra las cuentas que nunca confirmaron el correo, pasado el plazo del enlace (24 h)                          |

Además de estas, el `celery-worker` ejecuta bajo demanda la generación de embeddings, la materialización de producciones y el envío de los correos de cuenta (`filmai.enviar_correo`).

### Ollama (embeddings)

La búsqueda semántica y el chatbot necesitan un Ollama con el modelo `bge-m3`. Sin él los embeddings quedan en `failed` (el catálogo sigue visible) y el backfill nocturno los recupera cuando Ollama vuelve. Hay tres formas de tenerlo, según la máquina:

| Escenario                                             | Cómo                                                                                              | `OLLAMA_URL`                        |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------- | ----------------------------------- |
| WSL con Ollama instalado en Windows (por defecto)     | `docker compose --profile ollama-windows up -d ollama-puente` (puente `socat` en el puerto 11435) | `http://host.docker.internal:11435` |
| Docker Desktop con Ollama en Windows                  | Sin puente: llega directo                                                                         | `http://host.docker.internal:11434` |
| Ollama en un contenedor (producción u otras máquinas) | `docker compose --profile ollama up -d ollama`                                                    | `http://ollama:11434`               |

El modelo se baja una sola vez. Con el contenedor: `docker compose exec ollama ollama pull bge-m3`; con Ollama en Windows, `ollama pull bge-m3` desde Windows. `OLLAMA_KEEP_ALIVE` controla cuánto queda el modelo en memoria (en un servidor, `-1m`). Los dos perfiles son opcionales y no cuentan entre los 6 servicios por defecto.

### Tests

Mientras se trabaja alcanza con correr solo lo que se toca: `docker compose exec backend python manage.py test <app>` para una app del backend y `npx vitest --changed` dentro de `frontend/` para los tests que dependen de los archivos modificados. Antes de abrir el PR se corre la suite completa —`docker compose exec backend python manage.py test` y `npm run test:unit`—, porque el CI es la única puerta automática. En los PR el CI filtra por ruta (job «Qué cambió»): si solo cambió documentación, o solo `frontend/` o solo `backend/`, salta lo que no corresponde; en un push a `develop` o `main` corre todo. En el backend, `--durations 15` lista los 15 tests más lentos de la corrida.

### Configuración inicial (solo la primera vez)

1. **Crear el `.env`** desde la plantilla y completar las variables obligatorias:

   ```bash
   cp .env.example .env
   ```

   - `SECRET_KEY`: generar con `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`.
   - `POSTGRES_PASSWORD` y `DJANGO_SUPERUSER_PASSWORD`: contraseñas de desarrollo.
   - `REDIS_PASSWORD`: sin ella `docker compose up` aborta a propósito. Generarla con `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Con ella definida, las URLs de Redis y Celery se arman solas.
   - Las claves externas (`TMDB_API_KEY`, `GOOGLE_CLIENT_ID`, `LLM_API_KEY`) se necesitan para las funciones que las usan (catálogo, acceso con Google y chatbot); sin ellas esas funciones no andan. Ver los comentarios de `.env.example`.

### Credenciales de desarrollo

El backend crea automáticamente un superusuario al arrancar, usando las variables `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_EMAIL` y `DJANGO_SUPERUSER_PASSWORD` del `.env`. Entrar a `/admin/` con esos datos y cambiar la contraseña tras el primer acceso.

#### Cuentas de prueba

El comando `seed` crea tres cuentas de desarrollo con el email verificado,
idiomas conocidos y la misma contraseña:

| Email                   | Contraseña     | Idioma       |
| ----------------------- | -------------- | ------------ |
| `usuario001@filmai.com` | `Password123!` | Español (es) |
| `usuario002@filmai.com` | `Password123!` | English (en) |
| `usuario003@filmai.com` | `Password123!` | Español (es) |

La migración de idioma no rellena las cuentas anteriores ni cambia
`LANGUAGE_CODE`. Sin preferencia guardada, el backend usa `Accept-Language`
(pesos y regiones), con inglés como respaldo. El registro normal y Google
guarda el idioma activo; se cambia con `PUT /api/settings/` enviando
`{"idioma": "en"}` o `{"idioma": "es"}`. Los datos de usuario y perfil lo
exponen en lectura. `seed --solo-resenas` conserva los idiomas existentes.

Para recrear los datos de desarrollo, cuando el integrante decida hacerlo:

```bash
docker compose exec backend python manage.py seed
```

> **Advertencia:** `seed` es destructivo para cuentas, calificaciones, reseñas, listas y chats: los elimina y recrea. No elimina el superusuario creado por el entrypoint.
>
> Por defecto el catálogo es **real**: trae de TMDB los más votados de 15 géneros (9 de películas, 6 de series, ~60 títulos) y arma sobre ellos calificaciones cercanas a la nota de TMDB, reseñas en el idioma de cada cuenta, Vistas/Favoritos/Pendientes coherentes y dos listas temáticas por cuenta. No borra producciones reales, solo las sintéticas de Faker que hubiera; necesita `TMDB_API_KEY` y red. Con `python manage.py seed --sintetico` trabaja sin conexión con producciones de Faker, pero sus `id_tmdb` pueden chocar con títulos reales y la ficha mostrar otra producción.
>
> Con `--sintetico`, si el catálogo tiene más de 100 producciones (lo pobló `seed_catalogo`, la sync o la navegación), `seed` **se niega** a borrarlo: son horas de llamadas a TMDB y el borrado se lleva calificaciones, reseñas y listas. Para forzarlo: `python manage.py seed --sintetico --borrar-catalogo`.

#### Agregar reseñas sin tocar el catálogo (`seed --solo-resenas`)

Cuando el catálogo ya está poblado, el reset completo se niega a correr y forzarlo tira horas de TMDB. Para sumar calificaciones y reseñas de desarrollo **sin borrar nada**, sobre el catálogo y las cuentas de prueba existentes:

```bash
docker compose exec backend python manage.py seed --solo-resenas
```

El comando lleva cada cuenta de desarrollo activa y sin permisos de staff (`@filmai.com`) hasta **15 calificaciones**, o hasta cubrir el catálogo si tiene menos producciones. Conserva las calificaciones y reseñas existentes; completa las reseñas con texto hasta cubrir al menos el 60 % de esas notas, incluso si las calificaciones ya existían. Cada reseña depende de una calificación. Una de cada siete reseñas nuevas nace inactiva (`activa=False`) para probar la moderación (CU-017). Repetirlo con el mismo catálogo y cuentas no agrega filas.

#### Poblar a gran escala (`seed_masivo`)

Para probar con volumen (listas largas, moderación, búsqueda, chatbot) está `seed_masivo`: por defecto 500 cuentas (`masivo0001@filmai.com`…, más `usuario001..003`, todas con `Password123!`), unas 38 calificaciones por cuenta en promedio (cola larga, de 3 a 300), 80 % con reseña y 1 de cada 7 reseñas inactiva. Corre sobre el catálogo que ya exista (necesita al menos 20 producciones con póster) y tarda unos segundos.

```bash
docker compose exec backend python manage.py seed_masivo               # agrega las cuentas que falten, no borra nada
docker compose exec backend python manage.py seed_masivo --reiniciar   # DESTRUCTIVO
docker compose exec backend python manage.py seed_masivo --usuarios 50 --semilla 7 --calificaciones-medias 20 --porcentaje-resenas 60
```

> **Advertencia:** `--reiniciar` borra **todos** los usuarios que no son staff, con sus correos, cuentas de Google, calificaciones, reseñas, listas y chats. Conserva el staff y el catálogo. Sin `--reiniciar` el comando es idempotente por correo y solo crea las cuentas que faltan.

Las reseñas salen del corpus versionado `backend/seed_data/resenas.jsonl.gz` (redactado con un modelo, ver `docs/decisiones.md`); sin entrada para un título usa las plantillas por género de `backend/seed_data/plantillas_genero.json` y, si faltan, las de `seed`. Flujo completo para armar el corpus (los lotes van a una carpeta de trabajo, nunca al repositorio):

```bash
docker compose exec backend python manage.py seed_catalogo
docker compose exec backend python manage.py preparar_corpus_resenas --top 400 --lote 25 --por-votos 40 --salida /tmp/corpus
# generar DIR/salida_*.jsonl (una línea {id_tmdb, tipo, idioma, banda, textos} por producción, idioma y banda)
docker compose exec backend python manage.py compilar_corpus_resenas /tmp/corpus
docker compose exec backend python manage.py seed_masivo --reiniciar
```

`preparar_corpus_resenas --por-votos N` ordena por los votos reales de TMDB (`vote_count.desc`, N páginas de películas y un tercio de series; sin la opción, por orden de inserción) y salta lo que ya está en el corpus; con `--omitir-existentes` también salta lo que ya tiene archivo en la carpeta. Especificación: `openspec/specs/seed-masivo/spec.md`.

Para abrir Swagger UI o descargar el esquema OpenAPI, iniciá sesión primero en `/admin/` con una cuenta `is_staff`. Ambas rutas usan esa sesión de administración.

#### Poblar el catálogo desde TMDB (`seed_catalogo`)

La sync nocturna mantiene el catálogo fresco pero no lo hace crecer (lee la página 1 de cuatro listados). Para darle volumen —el catálogo es el espacio de búsqueda del chatbot— está el seed, que recorre TMDB por **género × década × tipo** (210 combinaciones, barajadas) y materializa lo que encuentra, los más votados de cada combinación primero:

```bash
docker compose exec backend python manage.py seed_catalogo                 # 2.000 producciones, ~25–50 min
docker compose exec backend python manage.py seed_catalogo --limite 10000  # ~2–4 h
docker compose exec backend python manage.py seed_catalogo --dry-run       # recorre y cuenta, no escribe
```

- **Se puede cortar con Ctrl-C y volver a correr**: lo que ya está en la base y fresco se saltea sin pedirle nada a TMDB, y el orden es siempre el mismo, así que retoma donde quedó. `--limite` cuenta lo que materializa _esa_ corrida.
- Cada producción son 3 llamadas a TMDB (detalle, créditos, keywords), ~0,7 s medidos. Si una corrida larga empieza a recibir 429 (Too Many Requests), `--pausa 0.5` espera medio segundo entre producciones.
- Otras opciones: `--desde-anio 1950` (default 1970), `--tipos movie` (default ambos).
- Los embeddings de lo sembrado los genera Ollama en segundo plano; si Ollama no estaba disponible quedan en `failed` y el backfill nocturno los recupera.

#### Otros comandos de `manage.py`

```bash
docker compose exec backend python manage.py chatear --usuario usuario001 --mensaje "algo de ciencia ficción"   # habla con el chatbot desde la terminal
docker compose exec backend python manage.py chatear --usuario usuario001 --golden                                # corre el set dorado (chatbot/golden.yaml), no guarda nada
docker compose exec backend python manage.py rellenar_traducciones --limite 500 --lote 200   # completa generos_ids y ProduccionTraduccion; idempotente
docker compose exec backend python manage.py reparar_recursos_usuarios --dry-run             # asegura las listas predeterminadas y el chat de cada usuario
docker compose exec backend python manage.py exportar_contrato   # regenera contracts/error-codes.json
docker compose exec backend python manage.py exportar_enums      # regenera contracts/enums.json
```

`chatear` usa la `LLM_API_KEY` del `.env`, así que cada mensaje tiene costo; con `--guardar` guarda el turno en el chat del usuario, y `--idioma es|en` elige el idioma. `reparar_recursos_usuarios` acepta `--usuario-id` para tocar a un solo usuario. Los dos `exportar_*` aceptan `--salida` para escribir en otra ruta.

Para verificar el envío de emails usando el backend configurado:

```bash
docker compose exec backend python manage.py send_test_email
```

En desarrollo, `RESEND_TEST_RECIPIENT` puede redirigir el envío al destinatario de prueba configurado en `.env`.

Con `EMAIL_BACKEND=filmai.email_backends.RespaldoBackend` el correo sale por Resend y, si Resend no puede tomarlo (caída, cuota agotada, clave inválida), por Brevo; un correo que Resend aceptó nunca se reenvía. Se configura con `BREVO_API_KEY`, `BREVO_FROM_EMAIL` (remitente único verificado en Brevo) y, solo en desarrollo, `BREVO_TEST_RECIPIENT`; la opción C de `.env.example` lo explica. Los correos de cuenta (confirmación, reenvío, reset y aviso de cambio de contraseña) no salen dentro del pedido: `enviar_correo()` los renderiza y encola la tarea `filmai.enviar_correo`, que el `celery-worker` envía con el backend configurado. Si fallan los dos proveedores, la tarea reintenta con espera creciente durante ~1 hora (el enlace vale 24 horas); con el worker detenido el registro responde igual 201 (Created) y el correo sale cuando vuelve. Si Redis está caído y el correo no se puede encolar, el registro y el reenvío responden 503 (Service Unavailable) con el código `email_unavailable` y ese intento no gasta el límite de pedidos. Para ver un envío: `docker compose logs -f celery-worker`. `send_test_email` no usa la cola: envía directo, para diagnosticar el proveedor.

---

## Accesibilidad

FilmAI se desarrolla siguiendo los principios **POUR** de las **WCAG 2.1** con nivel de conformidad **AA**:

- **Perceptible (Perceivable):** la información y los componentes de la interfaz se presentan de forma que los usuarios puedan percibirlos. Contraste mínimo de 4.5:1 para texto normal y 3:1 para texto grande. Textos alternativos en imágenes informativas. Estructura jerárquica de encabezados sin saltos de nivel.
- **Operable (Operable):** los componentes de la interfaz y la navegación se operan completamente mediante teclado. Indicador de foco visible en todos los elementos interactivos. Alternativas accesibles para drag and drop (botones "Mover arriba" / "Mover abajo"). Tecla Escape para cerrar modales.
- **Comprensible (Understandable):** los formularios incluyen etiquetas asociadas, mensajes de error descriptivos vinculados mediante `aria-describedby` y validación inline. El contenido permanece legible con zoom del 200%.
- **Robusto (Robust):** se utilizan roles ARIA apropiados (`role="switch"`, `role="alert"`, `aria-live`) para garantizar compatibilidad con lectores de pantalla y tecnologías de asistencia.

Referencia de verificación: [WebAIM WCAG 2 Checklist](https://webaim.org/standards/wcag/checklist).

---

## Documentación relacionada

| Documento                                                                                     | Contenido                                                 |
| --------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| [`01_Presentación Idea-Proyecto`](docs/01_Presentaci%C3%B3n%20Idea-Proyecto.docx.md)          | Propuesta inicial, problemática y objetivos               |
| [`02_Especificación de Requerimientos`](docs/02_Especificaci%C3%B3n%20de%20Requerimientos.md) | Requerimientos funcionales, no funcionales y casos de uso |
| [`03_Modelos de Datos y de Diseño`](docs/03_Modelos%20de%20Datos%20y%20de%20Dise%C3%B1o.md)   | Diagrama de clases y modelo relacional                    |
| [`04_Lineamientos UI`](docs/04_Lineamientos_UI.md)                                            | Índice de pantallas: canvas de Claude Design y specs      |
| [`05_Plan de Desarrollo`](docs/05_Plan_de_Desarrollo.md)                                      | Tareas, criterios y estado de los módulos                 |
| [`06_TMDB API Referencia`](docs/06_TMDB_API_Referencia.md)                                    | Referencia técnica de la API de TMDB                      |

### Multiidioma

Toda la interfaz, incluido el chatbot, funciona en inglés y español. Los textos viven en [traducciones/](traducciones/); consultá [la guía](traducciones/guia.md) para textos, errores, formatos, selectores y verificaciones.

## Créditos y licencias de terceros

- **Detección de idioma del chatbot**: usa [fast-langdetect](https://github.com/LlmKira/fast-langdetect) con el modelo de identificación de idioma `lid.176` de fastText (Facebook/Meta), distribuido bajo la licencia [Creative Commons Attribution-ShareAlike 3.0](https://creativecommons.org/licenses/by-sa/3.0/) (CC BY-SA 3.0). Referencia: A. Joulin, E. Grave, P. Bojanowski, T. Mikolov, «Bag of Tricks for Efficient Text Classification», 2016. El modelo no se modificó.
