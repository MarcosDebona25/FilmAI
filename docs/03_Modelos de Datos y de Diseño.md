# SEMINARIO INTEGRADOR

## PLANTILLA 03: MODELOS DE DATOS Y DE DISEÑO

**TÍTULO DE LA IDEA/PROYECTO: FilmAI**

| Fecha de Presentación |
| :-------------------: |
|      12/12/2025       |

### Integrantes del equipo de trabajo

| Integrante             |
| :--------------------- |
| Debona, Marcos Joel    |
| Gaitan, Gonzalo Andrés |

### 1. Listado de modelos generados

- **MODELO 1:** Diagrama de Clases (estructura)
- **MODELO 2:** Diagrama de Tablas (datos)

---

### 2. Modelo 1

#### 2.1 Modelo 1: Gráfico

> **Nota:** El Diagrama de Clases se dibuja desde la página "Diagrama de Clases" del archivo de diagramas que acompaña a esta plantilla, que es la fuente de verdad del modelo.

#### 2.2 Modelo 1: Descripción y justificación de elementos más importantes

**Relaciones:**

- **Usuario (entidad unificada):** las entidades Persona, Usuario y Administrador se unificaron en una única entidad Usuario. El rol de administrador no es una entidad aparte: es un atributo de la cuenta que habilita el panel de administración. Así una misma persona no necesita dos registros y la autenticación trabaja sobre una sola entidad.

- **Usuario - Chat:** la cardinalidad del modelo es 1..\* porque un usuario podría realizar consultas en diversos chats, separando temas de conversación. En esta versión cada usuario tiene un único chat; los chats múltiples quedan como mejora futura (ver "Chats múltiples" más abajo).

- **Chat - Mensaje:** un chat puede existir con o sin mensajes: se crea junto con la cuenta del usuario y los mensajes se van guardando a medida que el usuario y el chatbot intercambian consultas y respuestas. La relación se modela como composición porque un mensaje no puede existir sin un chat asociado sobre el cual fue enviado.

- **Usuario - Calificación:** la cardinalidad establecida permite que un usuario no tenga calificaciones asociadas (por ejemplo, al crear la cuenta) o tenga múltiples calificaciones (cuenta con trayectoria en el sistema). Un usuario califica cada producción una sola vez.

- **Usuario - Lista:** la cardinalidad es 4..\* porque no existen listas compartidas entre usuarios y porque cada usuario cuenta por defecto con cuatro listas predeterminadas, Favoritos, Pendientes, Viendo y Vistas, que no pueden eliminarse. Además, cada usuario puede crear otras listas personalizadas.

- **Reseña - Calificación:** la cardinalidad establecida refleja que una calificación (numérica) opcionalmente puede tener una reseña (textual) asociada. Se modela como relación de composición dado que una reseña no puede existir sin su respectiva calificación.

- **Calificación - Producción Audiovisual:** la cardinalidad se debe a que una producción puede tener múltiples calificaciones (incluyendo cero) y, consecuentemente, múltiples reseñas. Por otro lado, cada calificación corresponde a una única producción audiovisual.

- **Lista - Producción Audiovisual:** la relación muchos a muchos se debe a que una película o serie puede estar en múltiples listas distintas simultáneamente. Del mismo modo, múltiples listas pueden contener una misma producción audiovisual.

- **Producción Audiovisual - Producción Traducción:** una producción puede tener cero o una traducción por cada idioma distinto del inglés, con su título, sinopsis y póster en ese idioma. La producción guarda la versión canónica en inglés; si a la traducción le falta un campo, se usa el canónico.

- **Producción Audiovisual - Producción Embedding:** cada producción tiene a lo sumo una representación semántica (embedding), que usa la búsqueda del chatbot y las sugerencias de títulos parecidos. Se separa en otra entidad porque se genera después, en segundo plano, y tiene su propio estado (pendiente, en proceso, lista o fallida).

- **Calificar lleva a Vistas:** al calificar una producción, el sistema la agrega a la lista Vistas de ese usuario en la misma operación, y al eliminar la calificación la quita. Modificar la nota o eliminar solo el texto de la reseña no cambia Vistas. La relación no es una invariante: quitar una producción de Vistas conserva su calificación, y una producción puede estar en Vistas sin estar calificada.

- **Un estado por producción:** Pendientes, Viendo y Vistas forman un solo estado de visualización: para un mismo usuario, una producción está en a lo sumo una de las tres listas. Favoritos y las listas personalizadas son independientes. La regla la garantiza la capa de servicios, que cambia el estado en una única operación atómica sobre las tres listas.

**Observaciones:**

La especificación de los métodos se pensó originalmente para validarse con maquetas que permitieran evaluar de forma anticipada el ciclo de las relaciones y cómo estas pueden modificar los atributos internos de las entidades. Esa validación terminó haciéndose durante la implementación: las pantallas se diseñaron y construyeron después y, al hacerlo, el modelo se ajustó donde hizo falta. Por ejemplo, Usuario sumó el país, la fecha de aceptación de los Términos y Condiciones y el idioma; Lista sumó la clave de las listas predeterminadas y el orden de las personalizadas; Producción Audiovisual sumó la fecha de enriquecimiento y la disponibilidad en TMDB; y Mensaje sumó las tarjetas de títulos.

Se descartó la herencia entre Producción Audiovisual, Película y Serie porque no existe comportamiento diferenciado que justifique la creación de subclases. Además, los IDs de TMDB no garantizan unicidad entre películas y series, lo que volvería más complejo el manejo de claves y referencias. Debido a esto, se unificaron ambos tipos en una única entidad con un atributo "tipo" que permite un diseño más simple; la combinación de ID de TMDB y tipo identifica a cada producción.

El desarrollo se fundamenta en una arquitectura en capas (vistas o controladores, servicios, acceso a datos y entidades) para separar la lógica de negocio del origen de los datos. Las llamadas a datos se centralizan en la capa de acceso a datos, la cual gestiona dos fuentes de información distintas:

- **Repositorio Externo (API TMDB):** se utiliza para realizar consultas de búsqueda, filtrado y obtención de detalles respecto al catálogo global de películas y series, con una caché por consulta e idioma.
- **Repositorio Local (base de datos propia):** se usa para la persistencia del dominio: Usuarios, Reseñas, Calificaciones, Chats (y Mensajes), Listas y el catálogo local de Producciones Audiovisuales, con sus traducciones y embeddings.

**Catálogo local, global y progresivo:** las películas y series se guardan en la base de datos local al abrir su ficha, cuando un usuario interactúa con ellas y, en segundo plano, cuando aparecen en los listados del catálogo (tendencias, estrenos, exploración y búsqueda). El guardado no depende de que una producción pertenezca a una lista o tenga una calificación: el catálogo local es uno solo, compartido por todos los usuarios. Es el espacio de búsqueda semántica del chatbot; los datos personales (calificaciones, listas e historial) se usan para personalizar y ordenar los resultados, nunca para acotar qué se puede encontrar. El catálogo arranca con una carga inicial de títulos populares, en tendencia, novedades y una muestra variada por género, año y tipo, y crece con lo que los usuarios ven. No se copia todo TMDB.

**Sincronización con TMDB:** una tarea nocturna, en horario de baja actividad, actualiza los metadatos de las producciones populares, en tendencia y novedades, y pide la generación de los embeddings de las producciones nuevas o modificadas (CU-021). Además, renueva las producciones guardadas hace más de 150 días, porque los términos de TMDB no permiten conservar su contenido más de 180 días sin refrescarlo. La sincronización respeta los límites de uso de la API de TMDB. Es un mecanismo de mantenimiento, no un requisito para navegar: el catálogo se consulta en vivo.

**Chats múltiples:** el modelo de clases contempla varios chats por usuario (1..\* en el diagrama de clases, 1:N en el de tablas), pero esta versión implementa uno solo, garantizado por una restricción de unicidad. Los chats múltiples quedan documentados como mejora futura y requerirán quitar esa restricción.

En la entidad Mensaje, el atributo autor permite distinguir si el mensaje proviene del usuario o del chatbot, sin necesidad de crear una segunda entidad para manejar los roles dentro del chat.

---

### 3. Modelo 2

#### 3.1 Modelo 2: Gráfico

> **Nota:** El Diagrama de Tablas se dibuja desde la página "Diagrama de Tablas" del mismo archivo de diagramas.

#### 3.2 Modelo 2: Descripción y justificación de elementos más importantes

**Relaciones:**

- **Lista - Produccion Audiovisual (tabla Tiene):** como la relación entre estas dos tablas es N a N, se crea la tabla intermedia "Tiene", con las FKs idLista e idProduccion y una restricción de unicidad sobre ese par, que evita que una misma producción se repita dentro de una lista y mantiene la integridad referencial. La tabla tiene además su propia clave primaria (idTiene), que simplifica referenciar un ítem puntual, y el campo fechaAgregado (TIMESTAMP), que registra cuándo se agregó cada ítem y permite ordenar las listas por fecha.

- **Usuario - Calificación:** en Calificación se incluye como FK el idUsuario. Esto modela una relación 1 a N donde un usuario puede hacer varias calificaciones, pero cada calificación pertenece a un único usuario. Una restricción de unicidad sobre (idUsuario, idProduccion) impide calificar dos veces la misma producción, y otra de verificación exige que el valor esté entre 1 y 10.

- **Usuario - Lista:** la tabla Lista tiene una FK idUsuario, lo que indica que cada lista le pertenece al usuario que la creó. Un usuario puede tener varias listas (tanto las predeterminadas como las personalizadas), sin repetir nombres.

- **Identidad de las listas predeterminadas:** las listas predeterminadas se identifican por el campo clave (favoritos, pendientes, viendo o vistas) y no por su nombre, que se guarda en español; la interfaz muestra la etiqueta del idioma activo. Las listas personalizadas no tienen clave. Dos restricciones lo protegen: un usuario tiene a lo sumo una lista por clave, y toda lista predeterminada lleva clave y ninguna personalizada la lleva.

- **Orden de las listas personalizadas:** el campo orden (INTEGER positivo) fija la posición de cada lista personalizada. Las predeterminadas van siempre primero en un orden fijo y no lo usan; las nuevas se agregan al final.

- **Usuario - Chat:** Chat también tiene una FK idUsuario, lo que muestra que cada chat es creado por un usuario en particular. El modelo permite varios chats por usuario (1:N); en esta versión una restricción de unicidad sobre idUsuario deja uno solo (ver "Chats múltiples").

- **Chat - Mensaje:** Mensaje contiene una FK idChat, de modo que todos los mensajes pertenecen a un chat específico. Un chat puede tener muchos mensajes, pero cada mensaje se guarda siempre dentro de un único chat.

- **Calificación - Reseña:** la relación se maneja como una composición: la Reseña depende de la Calificación. La FK idCalificacion en Reseña hace que una reseña no pueda existir por sí sola; siempre surge a partir de una calificación. La Calificación puede existir sin reseña, pero no al revés. El campo activa de la reseña permite que un Administrador la desactive sin borrarla.

- **Calificación - Produccion Audiovisual:** toda calificación debe estar asociada a una producción mediante la FK idProduccion. Esto permite que una producción tenga muchas calificaciones, pero cada calificación corresponde a una única producción.

- **Produccion Audiovisual (entidad base):** esta tabla reúne los datos sincronizados desde TMDB (título, póster, sinopsis, géneros, reparto, directores, palabras clave, duración, temporadas y episodios) en su versión canónica en inglés, de la que sale el texto de los embeddings. La combinación (idTMDB, tipo) es única. Los géneros se guardan también por su ID de TMDB, para mostrar su nombre en el idioma activo. fechaEnriquecimiento registra cuándo se trajo por última vez el detalle completo de TMDB; si es nula, la fila nunca se completó (por ejemplo, porque nació de un listado, que trae el título pero no el reparto ni las palabras clave). Desde esta tabla se relacionan tanto las calificaciones como los ítems de las listas.

- **Produccion Audiovisual - Produccion Traduccion:** una producción puede tener cero o una traducción por idioma no canónico (título, sinopsis y póster en ese idioma). La FK idProduccion elimina en cascada y una restricción de unicidad sobre (idProduccion, idioma) impide repetir una traducción. Un campo vacío indica que TMDB no tiene esa traducción y se usa el canónico.

- **Produccion Audiovisual - Produccion Embedding:** relación 1 a 1 (la FK idProduccion es única). La tabla guarda el vector del texto canónico de la producción (título, géneros, directores, reparto, palabras clave y sinopsis) en una columna vectorial con un índice para búsqueda por similitud. Los datos cuantitativos (nota, año, duración, tipo, estado) no forman parte del vector: se filtran aparte. Para no recalcular sin motivo, guarda un hash del texto y la versión del modelo de embeddings; solo se regenera si cambió alguno de los dos. Su estado (pending, processing, ready, failed) refleja la generación en segundo plano, y una restricción exige que un embedding listo tenga su vector. La búsqueda semántica solo usa los embeddings listos.

**Observaciones:**

La herencia entre Persona, Usuario y Administrador fue eliminada: existe una única tabla Usuario que concentra los campos de identidad (nombreUsuario, correo, contraseña) junto con los campos propios del usuario. El nombre de usuario es único sin distinguir mayúsculas. El rol de administrador se representa con un atributo de la cuenta.

El campo "contexto" del Chat se guarda como JSONB (JSON Binary) porque la información almacenada puede variar según el desarrollo de la conversación y no siempre sigue una estructura fija; por ejemplo, los títulos ya recomendados, para no repetirlos. PostgreSQL permite buscar y actualizar partes del JSONB, así que es una forma práctica y flexible de manejar estos datos sin complicar el modelo.

**Campos de Usuario:**

- fechaRegistro (DATE): fecha en que el usuario creó su cuenta; el perfil la muestra.
- avatarId (SMALLINT, por defecto 1): identificador de uno de los avatares predefinidos. El usuario no sube fotos propias. Un avatar retirado deja su identificador sin uso, para que nunca se reasigne a otra imagen.
- pais (VARCHAR(2)): país de la cuenta, como código de dos letras de una lista fija de países. Es obligatorio y no tiene valor por defecto. Se usa para mostrar en la ficha las plataformas disponibles en ese país, uso que figura en los Términos y Condiciones.
- idioma (VARCHAR(2), nulo): idioma de la aplicación, 'en' o 'es'. Las cuentas creadas antes del multiidioma pueden tenerlo nulo; en ese caso el sistema usa el idioma del navegador y, por último, inglés.
- fechaAceptacionTerminos (TIMESTAMP, nulo): momento en que la cuenta aceptó los Términos y Condiciones al registrarse. Es nulo solo en cuentas anteriores a esa exigencia.
- perfilPublico (BOOLEAN): reservado para controlar la visibilidad del perfil. Hoy se guarda sin efecto, hasta que exista una vista pública del perfil (mejora futura).
- notifRecomendaciones, notifReseñas y notifNovedades (BOOLEAN): preferencias de notificación por correo sobre recomendaciones semanales, reseñas en las listas del usuario y novedades de FilmAI. Hoy se guardan, pero esos correos todavía no se envían (mejora futura).
- contraseña (VARCHAR(128)): aloja el hash de bcrypt (RNF #2).
- La vinculación con Google no es un campo de Usuario: se registra aparte, con el identificador estable que entrega Google, y es la única referencia que se usa para reconocer la cuenta; no se usa el correo como identificador. Una misma cuenta de Google se vincula con un único usuario. Una cuenta creada con Google no tiene una contraseña utilizable hasta que el usuario la establezca mediante la recuperación de contraseña.

El estado de la cuenta (pendiente de confirmación, activa o baja) es el único dato que define si puede usarse. La baja (CU-007) solo cambia ese estado y cierra las sesiones: la fila del usuario y todas sus relaciones se conservan, sin borrados en cascada. Los nombres y apellidos compuestos conservan un espacio entre palabras; antes de guardarlos se quitan los espacios iniciales, finales y repetidos.

**Campos de Mensaje:**

- texto (TEXT): no se trunca la respuesta del chatbot, que puede ser larga. El mensaje del usuario admite hasta 500 caracteres; el límite se valida al recibirlo.
- tarjetas (JSONB): hasta 3 títulos que el chatbot mostró junto a su respuesta, con los datos con que se mostraron (título, póster, año y nota de TMDB). No es una relación con Producción Audiovisual: mostrar una tarjeta no guarda la producción en el catálogo local. Pasados 180 días, cada tarjeta se reduce a su ID de TMDB y su tipo, por los términos de TMDB, y al leer la conversación se reconstruye desde el catálogo local.

**Campos de Reseña y Producción Audiovisual:**

- texto de Reseña (VARCHAR(1000)): reseñas de hasta 1000 caracteres.
- sinopsis de Producción Audiovisual (VARCHAR(2000)): sinopsis completas sincronizadas desde TMDB.
- keywords de Producción Audiovisual (VARCHAR[]): palabras clave temáticas de TMDB, que forman parte del texto del embedding.

**Títulos que TMDB ya no ofrece:** los términos de TMDB no permiten conservar su contenido más de 180 días sin refrescarlo ni conservar títulos que ya no tiene. Dos campos de Producción Audiovisual sostienen la regla: disponibleEnTmdb (BOOLEAN, por defecto verdadero) y fecha404 (DATE, nulo), la primera noche en que TMDB no encontró el título. Si TMDB tampoco lo encuentra en una noche posterior y algún usuario lo usa (lo calificó, lo reseñó o lo tiene en una lista), la fila no se borra: queda solo con su ID de TMDB y su tipo, sin contenido de TMDB, y disponibleEnTmdb pasa a falso. Sin uso, la fila se borra. Para que una calificación o un ítem de lista nunca se pierdan, la base impide borrar una producción referenciada por ellos. Si TMDB vuelve a ofrecer el título, se restaura solo.

**Plataformas por país:** las plataformas donde ver una producción (datos de JustWatch a través de TMDB) no tienen tabla: se guardan solo en caché, por título, durante 12 horas, con una copia de respaldo de 7 días. Se filtran por el país de la cuenta.
