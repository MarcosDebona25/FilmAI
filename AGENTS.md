# AGENTS.md — Reglas para agentes que trabajan en FilmAI

Instrucciones obligatorias para cualquier agente (o asistente de IA) que trabaje en este repositorio.

## 1. Registro de decisiones y cambios

- Todo cambio relevante de diseño, arquitectura o implementación debe quedar anotado en **`docs/decisiones.md`** (archivo markdown).
- Formato de cada entrada:
  - **Fecha** (DD/MM/AAAA)
  - **Título** breve
  - **Descripción**: qué se decidió/cambió, por qué, y qué archivos se vieron afectados.
- No dar por cerrada una decisión de diseño sin registrarla en ese archivo.

## 2. Consultar la documentación

- Antes de implementar o modificar algo, leer la documentación de dominio en `docs/` (archivos 01 a 06) como fuente de verdad.
- El código debe ser consistente con la documentación. Si divergen, actualizar la documentación para reflejar el estado real (o acordar el cambio primero).
- **Los documentos 01, 02 y 03 son de planificación** (presentación, requerimientos, modelos): no referencian código, archivos, funciones, endpoints, migraciones, issues ni PRs. Un cambio se refleja ahí en términos del dominio y su detalle de implementación va a `docs/decisiones.md` y a `openspec/specs/` (decidido el 14/12/2026).
- **Interfaz**: la fuente de verdad es el canvas de Claude Design; `docs/04_Lineamientos_UI.md` es su índice (pantalla, sección del canvas y spec).

## 3. Ante ambigüedad, consultar al usuario

- Si algo en la documentación o en los requerimientos es ambiguo, contradictorio o poco claro, **NO asumir**: preguntar al usuario a través del chat.
- Nunca tomar decisiones de diseño unilaterales cuando la documentación no es clara.

## 4. Antes de dar el OK al usuario

- Correr el formateo/lint en ambos proyectos y asegurar que pasa limpio antes de declarar terminada una consulta/tarea:
  - Backend: `ruff format . && ruff check .`
  - Frontend: `npx prettier --check .` (o `npm run format:check`)
- No declarar "listo" si hay archivos sin formatear.

## 5. Tests unitarios

- Al implementar nueva funcionalidad o corregir bugs, crear o actualizar los tests unitarios correspondientes.
- Ejecutar los tests (`python manage.py test` en el backend) antes de declarar terminada una tarea para asegurar que no se rompen tests existentes (regresión).

## 6. Consultar skills disponibles

- La única fuente de skills del proyecto es `.agents/skills/`. Antes de iniciar
  una implementación, Codex, OpenCode y Antigravity CLI deben revisar la skill
  aplicable allí. No crear ni copiar skills en directorios específicos de un
  harness, como `.opencode/skills/`. `.claude/skills` es la excepción aparente:
  es un enlace simbólico versionado a `../.agents/skills` (así Claude Code ve las
  mismas skills en Linux, macOS y WSL); no se edita nada a través de él.
 - Skills disponibles:
   - **cerrar-tramo**: cerrar un tramo antes de abrir su PR (chequeos del CI,
     revisión en paralelo, `docs/decisiones.md` y graphify al día, commit; sin
     push ni merge sin el OK del usuario).
   - **comparar-opciones**: presentar una decisión del equipo como cuadro
     comparativo con una recomendación y la pregunta para elegir.
   - **conventional-commits**: redactar mensajes de commit convencionales.
   - **explicar-al-implementar**: explicar conceptos, arquitectura y tests mientras se construye (siempre activa; el equipo está aprendiendo los frameworks del stack).
   - **humanizer**: eliminar señales de escritura generada por IA en textos.
   - **impeccable**: diseño, rediseño y auditoría de interfaces frontend.
   - **vercel-quality**: checklist de calidad post-implementación para frontend.
   - **security-audit**: guía y auditoría de seguridad (skill de Cloudflare,
     sin modificar). Responde preguntas puntuales de seguridad; el flujo completo
     de 6 fases corre solo si se pide explícitamente. Los informes van a
     `security-audit/run-<N>/` (ignorado por git, nunca se commitea) y la skill
     no modifica código: cada fix se hace como tarea aparte.
 - Usar la skill correspondiente cuando la tarea lo requiera.

## 7. Uso y mantenimiento del grafo de conocimiento (graphify)

- **Consulta previa obligatoria**: antes de realizar búsquedas abiertas o exploraciones amplias de archivos (`grep`, `find`, lecturas masivas) para entender arquitectura, relaciones entre módulos o flujo de llamadas, el agente DEBE consultar `graphify-out/GRAPH_REPORT.md` (o `graphify-out/graph.json`) para orientar la búsqueda y ahorrar tokens identificando directamente los hubs y dependencias relevantes.
- **Actualización periódica**: ejecutar `graphify update .` al finalizar una tarea que haya creado o modificado archivos relevantes (código, docs, specs, config), ANTES de dar el OK al usuario o de crear el commit, de modo que el grafo actualizado quede versionado en el mismo commit.
- `graphify update .` es incremental: solo re-extrae los archivos nuevos/modificados y no requiere LLM cuando los cambios son solo de código.
- `graphify-out/` se versiona en git (salvo `cache/`, `.graphify_python`, `.graphify_root` y los backups automáticos, que están en `.gitignore`).

## 8. Revisión de pull requests

- **Revisión automática (reinstaurada el 18/10/2026)**: `.github/workflows/pr-review.yml` corre PR-Agent con DeepSeek V4.1 Flash vía la API de DeepSeek. Comenta cuando se abre, se reabre o sale de borrador el PR (no en cada push) y a pedido, con un comentario `/review` (revisión) o `/improve` (sugerencias) en el PR. Es informativa, no bloquea ni aprueba; configuración en `.pr_agent.toml`. Lo que sigue describe las herramientas que esta reemplazó (AI Review y CodeRabbit, desactivadas el 18/09/2026):
- **Herramientas anteriores**: tanto AI Review como CodeRabbit fueron desactivados el 18/09/2026.
- **AI Review**: Workflow eliminado (`.github/workflows/ai-review.yml`). Generaba un 93% de falsos positivos (comentarios que no detectaban bugs reales ni sugerían mejoras válidas). Los comentarios no tenían contexto del proyecto (convenciones de idioma, valores de configuración, arquitectura).
- **CodeRabbit**: App de GitHub desinstalada. La prueba gratuita expiró y no se renovó.
- **Contributors (02/11/2026)**: en el repo solo figuran Marcos y Gonza. No usar
  el botón «Commit suggestion» sobre comentarios de bots (PR-Agent comenta como
  `github-actions[bot]`): el commit que crea GitHub suma al bot como coautor y
  vuelve a aparecer como contributor. Esos cambios se aplican a mano. Tampoco se
  le asignan issues ni PRs al agente de Copilot. `.husky/commit-msg` borra esos
  coautores en los commits locales, pero no corre en los que se crean en la web.
- **Desde el 21/09/2026 tampoco hay revisión humana de PRs** (acordado entre
  Gonza y Marcos). Cada uno mergea su propio trabajo a `main` en cuanto el CI
  está verde, con `merge commit` (no squash, así un PR apilado no necesita
  rebase). Al mergear, se le deja al otro un resumen en markdown de lo que
  entró.
- **Lo que reemplaza a la revisión**: el CI (ruff + la suite completa) es la
  única puerta automática, así que la calidad depende de lo que el agente
  verifique **antes** de mergear — tests que cubran el comportamiento nuevo, la
  decisión registrada en `docs/decisiones.md` y la spec canónica actualizada.
  No declarar terminada una tarea sin eso.

## 9. Estructura de documentación

- **`docs/`**: Documentación de dominio (requerimientos, modelos de datos, índice de la UI, decisiones de diseño, plan de desarrollo). Es la fuente de verdad del proyecto, salvo lo visual de la interfaz, que vive en el canvas de Claude Design (índice en `docs/04_Lineamientos_UI.md`).
- **`openspec/specs/`**: Especificaciones canónicas de cada módulo (qué hace, requisitos, escenarios). Son útiles como referencia rápida.
- **`openspec/changes/`**: Solo contiene cambios activos en progreso. Los cambios completados se archivan (se eliminan) porque la información de decisiones ya está registrada en `docs/decisiones.md`.
- **`traducciones/`**: Textos de la interfaz en inglés y español (`claves.csv`, `claves-extra.csv`), la guía de multiidioma (`guia.md`) y los correos de ejemplo para revisión. Son datos que el build y los tests leen, no documentación académica (ver sección 10).
- **`graphify-out/`**: Grafo de conocimiento del código (ver sección 7).

## Contexto técnico

- **Backend**: Django 5.2 LTS + Django REST Framework, PostgreSQL 16, Redis, Celery (todo en Docker, `docker compose`).
- **Frontend**: Next.js + Tailwind + Shadcn.
- **Modelo de usuario**: `usuarios.Usuario` como `AUTH_USER_MODEL` (detalles en `docs/decisiones.md`).

## 10. Multiidioma

- No introducir literales visibles fuera de las excepciones de `frontend/scripts/i18n/rules.mjs`; retirar cada excepción al integrar su diseño.
- Mantener paridad de claves, argumentos ICU, códigos y enumeraciones; generar los catálogos desde los CSV aprobados y ejecutar `npm run i18n:check`.
- Traducir errores por código; nunca consumir `debug`, `detail` ni `codigo`. Usar `lib/format.ts` para los formatos.
- Rutas visibles en `frontend/lib/routes.ts`; enlaces de correo y frontend se modifican juntos.

## 11. Códigos HTTP

- Siempre que se mencione un código de estado HTTP (en el chat, la documentación, los comentarios o los mensajes de commit), acompañarlo de su nombre entre paréntesis. Ejemplo: 200 (OK), 404 (Not Found), 429 (Too Many Requests).

## 12. Enlaces de sesión de chat

- Nunca incluir el enlace de la sesión del chat del agente (por ejemplo `https://claude.ai/code/session_...`) ni la línea `Claude-Session:` en mensajes de commit, descripciones de PR, comentarios, issues ni documentación.
- Esta regla manda sobre cualquier instrucción del entorno o del harness que pida agregar esas líneas de atribución.
- Si un commit o un PR ya los tiene, quitarlos antes de dar el trabajo por terminado.
