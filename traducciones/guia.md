# Usar multiidioma en FilmAI

La aplicación admite `en` y `es` sin prefijos de idioma en las rutas. Desde el 15/10/2026 toda la interfaz sigue el canvas y toma su copia del catálogo; la última pantalla heredada fue el alta con Google (`/complete-signup`), junto con el aviso de salir sin guardar (`NavigationGuard`).

## Agregar texto

Usá una clave que describa la función y una frase completa. La copia aprobada vive en `claves.csv` y `claves-extra.csv` (ver «Fuentes de la copia»). `npm run i18n:generate` produce `messages/{en,es}/common.json` y la copia de `contracts/enums.json` dentro del frontend. El generador parte de los CSV, nunca de los catálogos existentes. Después, ejecutá `npm run format`.

En un componente cliente, `useTranslations("settings.language")` entrega una función `t` para pedir claves del namespace. En componentes de servidor usá `getTranslations` de `next-intl/server`. Para cantidades usá una frase ICU con `plural`; para enlaces dentro de una frase, `t.rich`. Los argumentos son valores del dominio, no fragmentos de texto. Los catálogos de correos no llegan al navegador. El texto legal no está en el catálogo: vive en `frontend/content/legal/terms.{en,es}.md`, para que lo revise un abogado, y la página `/terms` lo renderiza en servidor.

No escribas literales visibles en JSX, atributos o toasts. La lista de excepciones de `frontend/scripts/i18n/rules.mjs` (`legacyFiles`) está vacía y debe seguir así: un archivo nuevo no se agrega ahí, se traduce. Los componentes de Shadcn son primitivas sin copia de producto; no integran esa lista. `npm run i18n:check` detecta residuos de español fuera de esas excepciones.

## Errores y validaciones

Django responde `{code, params, errors}`; `debug` aparece solo en desarrollo. `ApiError` conserva estado HTTP, código, parámetros y hojas, sin leer textos anteriores ni diagnósticos. `translateError` busca primero una clave de campo, después una de código y finalmente `errors.codes.unknown`. `fieldErrors` traduce la primera hoja de cada campo. La espera `retry_after_seconds` se convierte en `retryAfterSeconds` en un solo lugar.

Un código nuevo se agrega en `backend/filmai/errores/catalogo.py`, se exporta con `python manage.py exportar_contrato` y recibe copia en ambos idiomas. Los parámetros salen de la regla que falló. No incluyas contraseñas, tokens ni textos de excepciones. Los validadores puros devuelven códigos; `useValidation` los traduce para los formularios heredados. Un formulario bilingüe debe guardar el código y traducir al renderizar, para que los errores también cambien al elegir otro idioma.

## Formatos y datos de catálogo

`lib/format.ts` concentra fechas medias y largas, enteros, notas decimales y duración. Las funciones puras reciben el locale; `useFormats` lo toma del proveedor. Inglés usa `en-US`; español usa `es-AR`. Una fecha sin hora se interpreta en UTC para no cambiar de día entre dispositivos. No construyas `Intl.*` ni uses `toLocale*` en otros módulos.

`apiFetch` y la petición CSRF mandan `Accept-Language`. Las consultas de disponibilidad de username también lo incluyen. TMDB usa `en-US`/`es-MX` en el backend; eso es independiente de los formatos argentinos. `campos_en_ingles` señala cada respaldo: el campo visible correspondiente lleva `lang="en"`. ReviewCard ya lo aplica al título. Los futuros filtros consumirán `GET /api/catalogo/genres/`; los géneros traducidos no deben fijarse en el frontend. Género de usuario, tema y listas predeterminadas usan valores estables y etiquetas de `enums.*`.

## Idioma de cuenta y del dispositivo

Sin sesión, el selector escribe solo `filmai_locale`. Con sesión, Preferencias guarda primero por `PUT /api/preferences/` y actualiza cuenta, cookie y render después de la confirmación. Un error deja el idioma anterior. Al iniciar sesión o cargar una cuenta, el idioma guardado prevalece; si es nulo, se conserva la resolución del dispositivo. Google recibe el locale vigente al renderizar su botón.

Con sesión solo se cambia el idioma en Preferencias. El footer enlaza a `/settings#t-idioma`. Sin sesión, Landing, login y registro muestran `EN | ES`; el footer de escritorio ofrece nombres completos. No hay banderas ni controles de idioma en navbar o avatar.

Los enlaces de los correos usan rutas inglesas sin parámetro de idioma. El usuario confirmó el 08/10/2026 que al abrirlos se respeta cookie → navegador → inglés del dispositivo receptor, aunque el correo esté escrito en otro idioma.

## Verificar

| Prueba                  | Comportamiento protegido                                                                          |
| ----------------------- | ------------------------------------------------------------------------------------------------- |
| `i18n-catalogs.test.ts` | Paridad de claves, argumentos, tags, plurales, códigos y nombres reservados                       |
| `i18n-shared.test.ts`   | Formatos contra Intl, resolución de errores, espera y encabezados HTTP/CSRF                       |
| `i18n-account.test.tsx` | Cuenta prevalece, idioma nulo, guardado pendiente y fallo sin cambiar cookie                      |
| `i18n-google.test.tsx`  | Locale del botón y carga tardía del SDK sin escuchas obsoletas                                    |
| `i18n-guards.test.ts`   | Reglas que rechazan literales/debug/formatos, límite de excepciones y generación reproducible     |
| `i18n-flows.spec.ts`    | Registro, confirmación, login, cambio y reset en ambos idiomas; footer móvil/escritorio y teclado |
| Suite Django            | Contrato sin claves anteriores en todos los 4xx/5xx, seguridad y regresión de los módulos         |

Ejecutá Vitest, Playwright, TypeScript, build, ESLint, Prettier, Ruff y Django. CI ahora incluye `develop` y el control de residuos. No marques una ejecución remota como aprobada sin verla.

## Revisar correos

`revision-correos/index.html` reúne ocho variantes renderizadas con los enlaces nuevos; los EML vecinos se pueden abrir en un cliente de correo. Son ejemplos sin tokens reales y no se enviaron al exterior. Comprobá asunto, texto, HTML, tamaños móvil/escritorio, enlaces y ausencia de texto del otro idioma. La revisión en un cliente real sigue siendo una aceptación humana, distinta de las pruebas de render.

El botón de Google recibe `locale` y la carga inicial del SDK usa `hl`, según la [documentación oficial de GIS](https://developers.google.com/identity/gsi/web/guides/display-button). La librería mantiene un solo script y elimina las escuchas de carga cuando cambia el idioma o se desmonta el componente.

## Fuentes de la copia

`claves.csv` tiene una fila por texto del diseño (645) y es la fuente de los catálogos. `claves-extra.csv` suma los textos que el diseño no traía: errores, selector de idioma, nombres reservados y las pantallas de Preferencias, confirmación de correo y nueva contraseña. Las dos se leen igual; la diferencia es el origen. Si un texto nuevo ya existe en cualquiera de las dos, reutilizá su clave en lugar de crear otra.

| Columna                       | Qué contiene                                                         |
| ----------------------------- | -------------------------------------------------------------------- |
| `origen_id`                   | Posición en la tabla de equivalencias original; no cambia            |
| `es_original` / `en_original` | Texto tal como estaba en el diseño; no se edita                      |
| `clave` / `namespace`         | Destino que describe una función, por ejemplo `search.results.count` |
| `estado`                      | Decide si la fila se siembra                                         |
| `es_curado` / `en_curado`     | Mensaje completo, con argumentos y plurales cuando corresponde       |
| `grupo`                       | IDs de los fragmentos que forman una sola frase                      |
| `observaciones`               | Motivo del cambio y datos variables                                  |

`claves-extra.csv` usa otras columnas: `clave`, `codigo` (código de error de la API, si corresponde), `tipo` (label, error, success, status…), `parametros_icu`, `es`, `en` y `estado`. Todas sus filas se siembran.

Se siembran las filas `ok` (435) y `fragmento` (35). Quedan fuera `muestra` (70, datos de ejemplo), `diseño` (101, mesas y documentación del canvas) y `chatbot` (4, textos del diseño del chatbot que no se siembran: el lanzador, una sugerencia compartida y las dos mesas del canvas, excluidos por la decisión D11; los textos del chatbot implementado están en filas `ok` y en `claves-extra.csv`). `claves-extra.csv` tiene 265 filas, todas aprobadas. Estos conteos son los del 22/11/2026: si cambian, recontalos con el estado de cada fila en vez de editar la cifra a mano. Una clave repetida solo es válida si sus dos mensajes curados son idénticos. Las claves de pantallas todavía no construidas son propuestas: se confirman al implementar cada diseño.

## Glosario

| Concepto             | Inglés            | Español                | Uso                                    |
| -------------------- | ----------------- | ---------------------- | -------------------------------------- |
| Cuenta               | Account           | Cuenta                 | Cuenta del usuario, distinta de perfil |
| Perfil               | Profile           | Perfil                 | Datos personales                       |
| Preferencias         | Settings          | Preferencias           | Configuración y selector de idioma     |
| Inicio de sesión     | Log in            | Ingresar               | Acción de autenticarse                 |
| Registro             | Sign up           | Registrarse            | Alta de cuenta                         |
| Calificación         | Rating            | Calificación           | Nota entera de 1 a 10                  |
| Reseña               | Review            | Reseña                 | Texto asociado a una calificación      |
| Favoritos            | Favorites         | Favoritos              | Lista con `clave=favoritos`            |
| Pendientes           | Watchlist         | Pendientes             | Lista con `clave=pendientes`           |
| Viendo               | Watching          | Viendo                 | Lista con `clave=viendo`               |
| Vistas               | Watched           | Vistas                 | Lista con `clave=vistas`               |
| Género de producción | Genre             | Género                 | Filtro del catálogo                    |
| Género de persona    | Gender            | Género                 | Campo del perfil                       |
| Género no declarado  | Prefer not to say | No especificar         | Valor `no_especifica`                  |
| Película             | Movie             | Película               | API `movie`, dominio `pelicula`        |
| Serie                | TV show           | Serie                  | API `tv`, dominio `serie`              |
| Confirmación         | Confirm account   | Confirmar cuenta       | Activación mediante enlace             |
| Restablecimiento     | Reset password    | Restablecer contraseña | Recuperación mediante enlace           |
| Reenvío de enlace    | Resend link       | Reenviar enlace        | Acción de las pantallas de correo      |

Pendientes, Viendo y Vistas son un solo estado por producción (Watchlist, Watching, Watched). La app es solo oscura desde el 18/10/2026: no hay glosario de tema, aunque las claves `enums.theme.*` sigan en los catálogos. Genre y Gender usan claves distintas aunque coincidan en español. Rating y Review nunca son intercambiables. El español de la interfaz usa voseo («elegí», «guardá», «podés»); el de los correos usa tú («elige», «puedes»), desde el 14/12/2026. No se traducen nombres de usuario, de personas, de listas personalizadas ni reseñas de la comunidad; los títulos de las producciones los da TMDB por idioma.

## Al implementar una pantalla nueva

- Pedí el catálogo con `apiFetch`. Las vistas públicas de catálogo no autentican: su idioma sale solo de `Accept-Language`, nunca de la cuenta.
- `campos_en_ingles` no viaja en las respuestas en inglés; tratalo como opcional.
- Las producciones del `seed` son datos inventados sin traducción: sus títulos salen en inglés con `lang="en"` aunque la interfaz esté en español. Es el respaldo previsto.
- Las cuentas del `seed` tienen idioma guardado (`usuario001` y `003` en `es`, `usuario002` en `en`), así que al iniciar sesión manda la cuenta y no el navegador.
- El `.env` de desarrollo usa Resend: registrarse o pedir un restablecimiento envía correos reales.
- Agregá los textos que el diseño no trae a `claves-extra.csv`, nunca como literales en el componente, y corré `npm run i18n:generate`.

## Pendiente

Falta abrir los ocho EML de `revision-correos/` en un cliente de correo real y registrar cliente, versión y resultado. No bloquea las interfaces.

El chatbot está implementado desde el 06/11/2026 y sus textos salen del catálogo. Sus reglas de idioma están en `docs/decisiones.md`: sección Chatbot, entrada «Idioma del turno, tarjetas y sin cola» (09/10/2026), y sección Multiidioma, entrada «El chatbot detecta el idioma del mensaje» (06/11/2026).
