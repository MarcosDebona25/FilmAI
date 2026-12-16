# Informe final del Seminario Integrador

Material del informe que se entrega el 18/12/2026. El informe se arma en un Google Doc llamado «FilmAI - Entrega final», que no está enlazado acá porque este repositorio es público. Para editarlo, pedir acceso a Gonza.

## Qué lleva la entrega

| Apartado | De dónde sale |
| --- | --- |
| Carátula | Formato de las plantillas originales, con fecha 18/12/2026 |
| Plantillas 01, 02 y 03 | `docs/01`, `docs/02` y `docs/03`, con sus fechas de presentación originales |
| Decisiones del proyecto | [`decisiones.md`](decisiones.md) |
| Tecnologías utilizadas | [`tecnologias.md`](tecnologias.md) |
| Interfaces del sistema | [`capturas/`](capturas), numeradas igual que las figuras |

Los textos de esta carpeta son una copia del 16/12/2026. Si se corrige algo en el Google Doc, conviene pasarlo también acá. Lo mismo al revés: un cambio en `docs/01` a `docs/03` no llega solo al Google Doc.

## Archivos

- `decisiones.md`: las 22 decisiones que quedaron. Se eligieron las centrales y las que tienen un motivo que no está explicado en los docs 01 a 03.
- `decisiones-retiradas.md`: las que salieron, con su texto, por si hace falta recuperar alguna.
- `tecnologias.md`: para qué se usa cada tecnología y por qué se eligió.
- `capturas/`: las 18 imágenes del apartado de interfaces, hechas con cuentas de prueba.
- `diagramas/`: casos de uso, clases y tablas, dibujados con `generar.py` a partir de `docs/03_DiagramaCU.md` y `docs/03_DiagramaClases_DiagramaTablas.json`.

## Para revisar

- [ ] **Motivos de las tecnologías.** Varios no están registrados en el proyecto y se redactaron a partir de cómo se usa cada una. Confirmar sobre todo Next.js, TypeScript, Tailwind y shadcn/ui, next-intl, Django, Django REST Framework, OpenAPI, PostgreSQL, Redis, Celery, TMDB, Google, Resend, Docker y las herramientas de pruebas.
- [ ] **Diagramas.** Si hay una versión propia más actualizada, reemplazar estas imágenes.
- [ ] **Cardinalidad entre Chat y Mensaje.** El doc 03 dice que un chat puede no tener mensajes, pero la definición del diagrama decía `1..*`. Se corrigió a `0..*`.
- [ ] **Capturas de reseñas y de la vista general de listas.** No se incluyeron porque mostraban textos de prueba. Si se quieren sumar, hay que cambiar antes esos datos.
- [ ] **Rendimiento medido.** Salió de las decisiones porque es un resultado. Se puede agregar junto al RNF #4: 206 de 207 pedidos tardaron menos de 2 segundos (el texto está en `decisiones-retiradas.md`).
