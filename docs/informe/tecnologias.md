# Tecnologías utilizadas

Este apartado presenta las tecnologías principales de FilmAI, para qué se usa cada una y por qué se eligió.

## Cómo se conectan

El usuario accede desde el navegador a la interfaz, construida con Next.js, que se comunica con un servidor Django mediante una API. Django aplica las reglas del sistema y guarda los datos en PostgreSQL. La información de películas y series proviene de TMDB, y Redis conserva temporalmente sus respuestas. Las tareas que no deben hacer esperar al usuario se anotan en una cola y Celery las ejecuta en segundo plano. Cuando el usuario escribe al chatbot, Django envía la consulta a DeepSeek. Si el modelo necesita datos, pide una búsqueda y Django la ejecuta en TMDB, en las listas del usuario o en el catálogo local.

## Interfaz

| Tecnología | Para qué se usa | Por qué se eligió |
| --- | --- | --- |
| **Next.js 15 y React 19** | Todas las pantallas. React arma la interfaz con componentes y Next.js agrega las rutas y la generación de contenido en el servidor. | El contenido principal del inicio llega ya incluido en la página, y las rutas privadas redirigen al ingreso si no hay sesión. |
| **TypeScript** | Lenguaje de la interfaz. Agrega tipos a JavaScript. | Detecta, antes de ejecutar, usos incorrectos de los datos que llegan del servidor. |
| **Tailwind CSS y shadcn/ui** | Estilos, adaptación a celular y escritorio, y componentes básicos. | Los colores y las medidas se definen en un solo lugar, y los componentes quedan en el proyecto y se adaptan al diseño propio. |
| **next-intl** | Textos de la interfaz en inglés y español. | Admite plurales y variables, y cambia el idioma sin modificar las direcciones. |

## Servidor

| Tecnología | Para qué se usa | Por qué se eligió |
| --- | --- | --- |
| **Python y Django 5.2** | Reglas del sistema, acceso a los datos y panel de administración. | Incluye el manejo de la base de datos y el panel. La versión 5.2 tiene soporte extendido. |
| **Django REST Framework** | API que consume la interfaz. | Reúne la validación de datos, los permisos, la paginación y los límites de pedidos. |
| **OpenAPI (drf-spectacular)** | Descripción formal de la API. | Es la referencia común entre la interfaz y el servidor. Se genera desde el código, y una prueba avisa si quedó desactualizada. |
| **django-allauth y Simple JWT** | Registro, confirmación de correo, ingreso con Google y sesión. | Resuelven el acceso con librerías probadas, como se explica en las decisiones. |

## Datos y tareas en segundo plano

| Tecnología | Para qué se usa | Por qué se eligió |
| --- | --- | --- |
| **PostgreSQL 16** | Usuarios, listas, reseñas, conversaciones y catálogo local. | El modelo es relacional y la base garantiza reglas, como una sola calificación por usuario y título. |
| **pgvector** | Extensión de PostgreSQL para la búsqueda por significado. | No requiere otra base de datos y permite combinar la similitud con filtros de género, año o duración. |
| **Redis 7** | Copia temporal de las respuestas de TMDB y cola de tareas. | Reduce las consultas a TMDB, y un mismo servicio cubre los dos usos. |
| **Celery** | Correos, incorporación de títulos, embeddings y tareas nocturnas. | Permite programar tareas y reintentar las que fallan sin que el usuario espere. |

## Inteligencia artificial

| Tecnología | Para qué se usa | Por qué se eligió |
| --- | --- | --- |
| **DeepSeek** | Modelo de lenguaje del chatbot. | Se eligió la variante flash por su velocidad: en las pruebas, la mediana fue de 1,8 segundos para una respuesta simple y de 3,2 con una búsqueda. |
| **Ollama con BGE-M3** | Generación de los embeddings en un equipo propio. | No tiene costo por uso y relaciona consultas en español con sinopsis en inglés. Otro modelo evaluado solo trabajaba en inglés. |
| **fast-langdetect** | Detección del idioma de cada mensaje del chat. | Fue la opción con más aciertos entre las comparadas: 75 de 78 mensajes de prueba. |

## Servicios externos

| Tecnología | Para qué se usa | Por qué se eligió |
| --- | --- | --- |
| **API de TMDB** | Fichas, imágenes, reparto, búsquedas y plataformas donde ver cada título. | Reúne películas y series, con datos en los dos idiomas de la aplicación. |
| **Google OAuth 2.0** | Registro e ingreso con una cuenta de Google. | Evita crear otra contraseña y entrega un correo ya verificado. |
| **Resend y Brevo** | Correos de la cuenta. Brevo es el respaldo de Resend. | Ambos tienen un plan gratuito. Con dos proveedores, la falla de uno no impide confirmar una cuenta. |

## Infraestructura y calidad

| Tecnología | Para qué se usa | Por qué se eligió |
| --- | --- | --- |
| **Docker Compose** | Interfaz, servidor, base de datos, Redis y Celery en contenedores. | Los dos integrantes trabajan con el mismo entorno y lo inician con un solo comando. |
| **Pruebas de Django, Vitest y Playwright** | Pruebas del servidor, de los componentes y de recorridos completos en un navegador. | Cada herramienta cubre un nivel distinto. Playwright incorpora además controles de accesibilidad. |
| **Ruff, ESLint y Prettier** | Revisión y formato del código. | Mantienen un estilo común y detectan errores antes de compartir un cambio. |
| **Git, GitHub y GitHub Actions** | Historial, registro de tareas y controles automáticos. | Permiten trabajar en paralelo y comprobar cada cambio antes de integrarlo. |
