# FilmAI — Lineamientos de Diseño de Interfaces

> Desde el 14/12/2026 este documento es un **índice**. Las pantallas, los componentes y el sistema visual se definen en el canvas de Claude Design, que es la fuente de verdad de la interfaz. El comportamiento de cada pantalla (estados, validaciones, textos, accesibilidad específica) está en su spec de `openspec/specs/`. La versión completa anterior de este documento, con el detalle pantalla por pantalla, sigue en el historial de git (commit `79702574`).

---

## 1. Fuente de verdad

- **Canvas «FilmAI — Sistema y catálogo»** (Claude Design): https://claude.ai/artifact/2QjarXk7NRcVStDYtxfY9y. Tiene un artboard por pantalla, en escritorio y celular, agrupados en secciones numeradas, y el artboard «Sistema» con colores, tipografía y componentes.
- **Regla**: si el código difiere de un artboard, se rehace el código. Si una decisión de implementación cambia una pantalla, primero se ajusta el canvas.
- **Acceso**: el canvas no está en el repositorio; lo ve quien tenga acceso compartido. Las decisiones que lo cambian quedan en `docs/decisiones.md` y el estado de cada sección frente al código, en `docs/05_Plan_de_Desarrollo.md` («Estado de la interfaz frente al canvas»).
- **Idioma de los diseños**: los artboards están en inglés, el idioma nativo de FilmAI. El español sale de los catálogos de `traducciones/`.

## 2. Arquitectura de información

```
Pantallas de acceso (sin navbar)
├── Landing
├── Log in
├── Sign up (3 pasos) / Completar alta con Google
├── Confirmación de cuenta
└── Restablecer contraseña

App (navbar: Home · Explore · Lists · lupa · avatar)
├── Home                   ← descubrimiento: Recomendado, Tendencias, Novedades, Pendientes
├── Explore (/search)      ← catálogo con filtros; la lupa busca por texto, títulos y personas
├── Ficha de película/serie
├── Lists                  ← Favorites, Watchlist, Watching, Watched + personalizadas
└── Avatar                 ← My profile · Ratings & reviews · Settings · Log out

Chat: botón flotante «Ask FilmAI» en todas las pantallas salvo las de acceso (sin ruta propia)
```

Home y Explore (y la ficha) se ven sin sesión; calificar, las listas y el chat la exigen. En celular, una barra inferior reemplaza los enlaces de la navbar.

## 3. Mapa de pantallas

Las secciones son las del canvas.

| Pantalla                                   | Ruta                            | Caso de uso    | Sección del canvas                  | Spec                               |
| ------------------------------------------ | ------------------------------- | -------------- | ----------------------------------- | ---------------------------------- |
| Landing                                    | `/`                             | —              | 6 · Access                          | `i18n-core` (selector de idioma)   |
| Log in                                     | `/login`                        | CU-003         | 6 · Access                          | —                                  |
| Sign up en 3 pasos                         | `/register`                     | CU-001         | 16 · Sign-up by steps               | `auth-ui`                          |
| Completar alta con Google                  | `/complete-signup`              | CU-001, CU-003 | 16 · Sign-up by steps               | `auth-ui`                          |
| Confirmación de cuenta                     | `/confirm-email/[key]`          | CU-002         | 6 · Access                          | `auth-ui`                          |
| Restablecer contraseña                     | `/reset-password/[uid]/[token]` | CU-020         | 6 · Access                          | `emails`                           |
| Home                                       | `/home`                         | CU-008         | 2 · Home                            | `home-ui`, `recommendations-api`   |
| Explore y lupa de la navbar                | `/search`                       | CU-008, CU-010 | 4 · Explore, 13 · lupa de la navbar | `search-ui`, `navbar-search`       |
| Ficha de película o serie                  | `/movie/[id]`, `/tv/[id]`       | CU-008, CU-011 | 3 · Title page                      | `title-page-ui`                    |
| Modal de calificar y reseñar               | (en la ficha)                   | CU-015         | 3 · Title page + rating             | `title-page-ui`, `reviews-api`     |
| «More like {title}» y sugerencias de lista | (ficha y listas)                | CU-008, CU-012 | 14 · Similar titles                 | `similar-titles`, `list-detail-ui` |
| Botón de estado y lista Watching           | (ficha y listas)                | CU-011, CU-012 | 15 · Watching                       | `lists-ui`, `title-page-ui`        |
| «Dónde ver»                                | (en la ficha)                   | CU-008         | 17 · Stream or rent                 | `title-page-ui`                    |
| Lists                                      | `/lists`                        | CU-009, CU-012 | 7 · Lists                           | `lists-ui`                         |
| Detalle de lista                           | `/lists/[id]`                   | CU-009, CU-012 | 7 · Lists                           | `lists-ui`, `list-detail-ui`       |
| My profile                                 | `/profile`                      | CU-005, CU-006 | 8 · Profile and settings            | `profile-ui`                       |
| Settings                                   | `/settings`                     | CU-005, CU-007 | 8 · Profile and settings            | `profile-ui`                       |
| Ratings & reviews                          | `/my-reviews`                   | CU-015         | 5 · Ratings & reviews               | `profile-ui`, `reviews-api`        |
| Terms and Conditions                       | `/terms`                        | CU-001         | 8 · Profile and settings            | `tmdb-compliance` (créditos)       |
| Chat                                       | (panel, sin ruta)               | CU-013, CU-014 | 9 · Chatbot                         | `chat-ui`                          |
| 404 y error inesperado                     | (cualquier ruta)                | —              | 10 · Errors                         | —                                  |
| Acceso a la documentación de la API        | `/api/docs/` (Django)           | —              | 11 · Admin access                   | `admin-api-docs`                   |
| Correos transaccionales                    | —                               | CU-002, CU-020 | 12 · Emails                         | `emails`                           |

**Sin pantalla propia**: la gestión de usuarios (CU-016) y la moderación de reseñas (CU-017) se hacen en el Django Admin nativo, con el rol de administrador (`is_staff`/`is_superuser`). Los chats múltiples están en el modelo de clases, pero la interfaz tiene una sola conversación por usuario.

## 4. Reglas transversales

Lo que vale para todas las pantallas. El detalle visual está en el artboard «Sistema» del canvas.

- **Tema**: solo oscuro, como identidad de la marca (el claro se descartó el 18/10/2026). Acento dorado `#f5c518`, ligado a calificar.
- **Estados**: toda vista tiene carga, vacío con una salida y error con «Try again». Los esqueletos de carga son estáticos, sin pulso ni brillo.
- **Responsive**: 375, 768 y 1440 px como anchos de referencia; objetivos táctiles de 44 px en celular y letra de 16 px en los campos. Desde 1440 px la interfaz escala con la pantalla.
- **Chat flotante**: el botón «Ask FilmAI» abre un panel lateral en escritorio y una hoja inferior en celular; sin sesión está deshabilitado y el «Ask FilmAI» del pie lleva a iniciar sesión.

### 4.1 Idioma y selector de idioma

FilmAI es nativa en inglés (idioma por defecto) y admite español. Los formatos siguen al idioma (inglés: `8.5`, `41,355`, `Sep 28, 2026`; español: `8,5`, `41.355`, `28 sept 2026`).

| Contexto                                  | Control                                                                                                                                                |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Con sesión**                            | Solo en Settings, sección «Language»: segmentado `EN` / `ES`. Se aplica al confirmarse el guardado en la cuenta; un fallo conserva el idioma anterior. |
| **Pie de página con sesión**              | Muestra el idioma actual y enlaza a Settings. No cambia el idioma.                                                                                     |
| **Sin sesión: Landing, Log in y Sign up** | Pastilla `EN` / `ES` arriba a la derecha (escritorio y celular). Solo guarda la preferencia del navegador.                                             |
| **Pie de página sin sesión (escritorio)** | El mismo selector `EN` / `ES`.                                                                                                                         |

- Un único estilo de selector, sin banderas, con el nombre completo del idioma como etiqueta accesible. No hay selector en la navbar ni en el menú del avatar.
- Toda la copia sale de los catálogos de idioma (voseo en español) y los errores se muestran a partir de códigos.
- Los datos de TMDB (títulos, sinopsis, géneros, pósters) siguen el idioma activo; si falta una traducción, se muestra ese campo en inglés.
- Las rutas visibles están en inglés.

## 5. Accesibilidad (WCAG 2.1 AA)

Requisitos generales, que cada spec de pantalla concreta y los e2e verifican con axe-core a 375, 768 y 1440 px:

- **Contraste**: 4,5:1 para texto normal y 3:1 para texto grande y bordes de campos.
- **Teclado**: todo lo interactivo se opera con teclado, en un orden lógico y con foco visible (anillo de 2 px en el color de acento).
- **Diálogos**: el foco entra al abrir, vuelve al elemento que los abrió al cerrar y Escape los cierra; el contenido de atrás queda inerte.
- **Formularios**: cada campo tiene su etiqueta; los errores se asocian al campo, se anuncian y aparecen solo después de que la persona escribe o elige un valor inválido.
- **Nombres y textos alternativos**: los pósters y avatares informativos tienen texto alternativo; los decorativos, vacío. El nombre accesible de un botón con texto visible es ese texto.
- **Anuncios**: los toasts y los cambios que no mueven el foco se anuncian con regiones vivas.
- **Idioma**: `<html lang>` refleja el idioma activo y los fragmentos en otro idioma llevan su propio `lang`.
- **Movimiento**: las animaciones respetan la preferencia de movimiento reducido.
- **Zoom**: el contenido sigue usable al 200 %.
