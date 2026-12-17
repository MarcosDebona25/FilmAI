# Decisiones del proyecto

Este apartado reúne las decisiones más importantes de FilmAI, agrupadas por módulo. Abarca tanto las reglas de negocio de la plataforma como la forma en que se construyó. De cada una se explica qué se decidió y por qué.

## Acceso y sesión

### Registro local y con Google mediante librerías probadas

**Decisión:** El registro con correo y el ingreso con Google se apoyan en dj-rest-auth y django-allauth, dos librerías de Django. Las contraseñas se guardan con bcrypt. Ambos caminos piden los mismos datos de perfil y la aceptación de los Términos y Condiciones.

**Motivo:** La autenticación es una parte sensible del sistema, y estas librerías ya resuelven el protocolo de Google y la verificación del correo. Al ser proyectos muy usados y revisados por la comunidad, reducen el riesgo de cometer errores propios en un punto crítico y permiten dedicar más tiempo a las funciones de la plataforma.

### Tokens de sesión en cookies protegidas

**Decisión:** Los tokens que identifican la sesión viajan en cookies httpOnly, que el código JavaScript de la página no puede leer. Como el navegador envía las cookies automáticamente, cada operación que modifica datos exige además un código de verificación, que impide que otro sitio actúe en nombre del usuario (CSRF).

**Motivo:** Si un atacante lograra ejecutar un script en el sitio, no podría copiar los tokens de los usuarios. En la primera versión se guardaban en el almacenamiento local del navegador (localStorage), al que puede acceder cualquier script. El cambio reduce el daño posible de ese tipo de ataque, conocido como XSS.

### Límite de intentos de ingreso por cuenta y por origen

**Decisión:** El inicio de sesión admite hasta 10 intentos por minuto para una misma cuenta y 30 por minuto desde una misma dirección IP. Al superar el límite, el sistema rechaza los intentos siguientes e informa cuánto hay que esperar.

**Motivo:** Son dos ataques distintos: probar muchas contraseñas contra una cuenta, o probar muchas cuentas desde un mismo origen. Un solo límite dejaría uno de los dos sin cubrir. Se cuentan también los ingresos correctos, para que el límite no sirva como pista de que una contraseña era la indicada.

## Perfil y cuenta

### Baja lógica de la cuenta

**Decisión:** Dar de baja una cuenta cambia su estado y cierra sus sesiones, pero no borra sus datos. Solo un administrador puede reactivarla. Mientras tanto, nadie puede ingresar con ella ni registrar otra con el mismo correo o nombre de usuario.

**Motivo:** Conserva la integridad de las listas, las calificaciones y las reseñas, y permite revertir una baja. Que la reactivación dependa de un administrador evita que una cuenta dada de baja vuelva a abrirse por error o por un intento de ingreso de otra persona.

## Catálogo y TMDB

### Catálogo híbrido

**Decisión:** Los listados y las búsquedas se consultan en vivo a The Movie Database (TMDB). La base propia guarda la actividad de los usuarios y los títulos que necesita la búsqueda por significado. Un título se incorpora a la base cuando aparece en los listados, cuando alguien lo usa o mediante una carga automática.

**Motivo:** Ofrece un catálogo amplio y actualizado sin tener que almacenarlo completo. Copiar todo TMDB habría exigido mantener sincronizados muchos títulos que nadie iba a consultar. Depender solo de su API tampoco alcanzaba, porque las listas, las calificaciones y la búsqueda por significado necesitan datos propios.

### Caché y copia de respaldo

**Decisión:** Las respuestas de TMDB se guardan temporalmente en Redis para acelerar las consultas. Además, se conserva una copia de respaldo, por lo general durante 30 días, que se usa si TMDB no responde. La copia solo se usa ante una falla del servicio. Si TMDB responde que un título no existe, el sistema respeta esa respuesta.

**Motivo:** El catálogo depende de un servicio externo, y una falla de ese servicio no debería dejar inutilizable la aplicación. La caché también reduce la cantidad de pedidos a TMDB y acelera la navegación: una ficha ya consultada se obtiene en unos 30 milésimos de segundo, contra unos 180 la primera vez.

### Búsqueda por significado

**Decisión:** Cada título guardado se representa con un embedding, una lista de números que resume su contenido. Los embeddings se almacenan en PostgreSQL mediante la extensión pgvector y permiten comparar títulos por semejanza. La base de títulos es común a todos los usuarios y crece a medida que se usa el catálogo. Se cargó inicialmente con títulos de distintos géneros y décadas.

**Motivo:** Resuelve pedidos como «películas sobre segundas oportunidades», que los filtros por género o año no pueden expresar, sin incorporar otra base de datos. El mismo recurso sirve para tres funciones: las búsquedas del chatbot, los títulos parecidos de cada ficha y las sugerencias de las listas.

### «Recomendado para vos» según las calificaciones

**Decisión:** La página de inicio sugiere títulos de los tres géneros más frecuentes entre los que el usuario calificó con 7 o más. Excluye lo que ya vio, está viendo o tiene pendiente. Solo se consideran títulos con al menos 100 votos en TMDB.

**Motivo:** Ofrece recomendaciones personales sin depender del chatbot. Alcanza con que un título tenga uno de los tres géneros. En una prueba, exigir los tres a la vez reducía las películas posibles de 14.610 a 841. El mínimo de votos evita sugerir títulos casi desconocidos con una nota poco confiable.

## Listas y estado de visualización

### Un solo estado de visualización por título

**Decisión:** Un título puede estar en Pendientes, en Viendo, en Vistas o en ninguna. Al elegir un estado, sale del anterior. El cambio se hace en una sola operación, así que no puede quedar en dos a la vez. Si fue un error, el usuario tiene unos segundos para deshacerlo.

**Motivo:** Los tres describen momentos distintos de un mismo recorrido, y así la ficha, las listas y las recomendaciones parten de un dato sin contradicciones. En una versión anterior, un título podía figurar como pendiente y visto a la vez, y no quedaba claro si correspondía recomendarlo. La regla también simplifica la ficha, que muestra un solo botón de estado en lugar de varios.

## Reseñas y calificaciones

### La nota promedio es la de TMDB

**Decisión:** El promedio que muestra cada ficha es el de TMDB. Las calificaciones de los usuarios de FilmAI se ven en sus reseñas y no se mezclan con ese valor. Así, quien consulta una ficha distingue la valoración general del título de la opinión de cada usuario.

**Motivo:** El promedio de TMDB reúne muchos más votos que los que puede tener una plataforma nueva. Un promedio calculado con dos o tres calificaciones propias sería poco representativo, y combinar ambas fuentes daría un número difícil de interpretar.

### Reseñas anónimas tras la baja de una cuenta

**Decisión:** Cuando un usuario se da de baja, sus reseñas siguen publicadas sin su nombre ni su avatar. En su lugar se lee «Usuario dado de baja». Los datos se conservan internamente, por si un administrador reactiva la cuenta.

**Motivo:** Conserva el aporte a la comunidad y contempla el derecho de supresión de la Ley 25.326 de Protección de los Datos Personales. Si se ocultaran, los demás usuarios perderían contenido útil y cambiarían las cantidades que muestra cada ficha. Si conservaran el nombre, la persona seguiría expuesta después de haberse ido.

## Chatbot

### Respuestas basadas en datos reales

**Decisión:** El modelo de lenguaje no debe recomendar de memoria, sino consultar TMDB y la base propia mediante funciones que el sistema le ofrece. Si se detecta una recomendación hecha sin buscar, el sistema lo obliga a hacerlo. Dispone de siete funciones, entre ellas buscar por título, por persona, por filtros o por significado, y consultar las listas del usuario.

**Motivo:** Los modelos de lenguaje pueden inventar títulos o datos. Consultar fuentes reales reduce ese riesgo. También permite recomendar estrenos posteriores al entrenamiento del modelo y vincular cada sugerencia con su ficha en la plataforma.

### DeepSeek detrás de un adaptador

**Decisión:** El chatbot usa un modelo de DeepSeek, pero el resto del sistema se comunica con un adaptador propio. El proveedor se define por configuración. DeepSeek utiliza el mismo formato de comunicación que OpenAI, adoptado también por otros proveedores.

**Motivo:** Los modelos y sus precios cambian con rapidez. El adaptador permite pasar a otro proveedor compatible sin reescribir el chatbot. El modelo elegido cumplió con los tiempos de respuesta que fijaban los requerimientos en las pruebas realizadas.

### Respuesta en tiempo real

**Decisión:** El texto aparece a medida que el modelo lo genera, mediante Server-Sent Events (SSE), un mecanismo para que el servidor envíe datos de forma continua al navegador. La pregunta y la respuesta se guardan juntas al terminar, de modo que una respuesta cancelada no deja una conversación incompleta.

**Motivo:** Una respuesta completa puede tardar varios segundos. Mostrarla de a poco reduce la espera percibida. El usuario puede empezar a leer enseguida y cancelar si la respuesta no es lo que buscaba. Se eligió SSE porque solo hace falta enviar datos en un sentido, del servidor al navegador.

### Contexto personal en cada consulta

**Decisión:** El chatbot recibe lo que al usuario le gustó, lo que no le gustó, lo que vio y sus favoritos. Ese resumen se arma de nuevo en cada mensaje. Se consideran gustos las calificaciones de 7 o más, con un extracto de la reseña si existe, y disgustos las de 4 o menos.

**Motivo:** Permite recomendaciones propias de cada persona, que reflejan su última actividad y evitan lo que ya vio. Saber qué le disgustó es tan útil como saber qué le gustó, porque ayuda a descartar opciones. Al armar el resumen en el momento, una calificación recién hecha ya influye en la respuesta siguiente.

### Datos personales anonimizados

**Decisión:** El contexto enviado al proveedor no incluye el nombre ni el correo del usuario. Si esos datos aparecen en los textos que escribió, se reemplazan por una marca genérica. En las reseñas se reemplaza cualquier mención a su nombre. En el chat se reemplaza el nombre completo, pero se conserva un nombre suelto.

**Motivo:** El modelo es un servicio externo y no necesita saber quién es el usuario para recomendarle un título. Sus gustos alcanzan para personalizar la respuesta. El tratamiento de los nombres sueltos surgió de un caso concreto: alguien llamado Tom tiene que poder pedir películas de Tom Holland sin que el sistema borre ese nombre.

### Defensa contra la inyección de instrucciones

**Decisión:** Las reseñas y los datos externos llegan al modelo identificados como información, no como órdenes. Las funciones que puede usar solo consultan datos, y los enlaces o imágenes que escribe se muestran como texto. Las reseñas del usuario se envían dentro de un bloque delimitado que su propio texto no puede cerrar.

**Motivo:** Un usuario podría escribir en una reseña una instrucción destinada a alterar las respuestas del chatbot. Como ninguna instrucción escrita al modelo garantiza que siempre se cumpla, la protección no depende solo de ella: aunque el engaño funcionara, el chatbot no tiene forma de modificar datos del sistema.

### Evaluación con un conjunto fijo de preguntas

**Decisión:** La calidad del chatbot se controla con 25 casos que se ejecutan contra el modelo real. Los resultados se revisan a mano. Los casos incluyen pedidos por género, por persona y por idea, preguntas en inglés, conversaciones con mensajes previos e intentos de manipular al chatbot.

**Motivo:** Permite comparar el comportamiento antes y después de cada cambio en las instrucciones del modelo. La revisión es manual porque el modelo no responde dos veces igual: una comprobación automática podría dar por buena una recomendación poco adecuada o rechazar una correcta.

## Administración

### Django Admin en lugar de un panel propio

**Decisión:** La gestión de usuarios y la moderación de reseñas se realizan desde el panel de administración que incluye Django, adaptado a esas tareas. Desde allí se buscan y filtran cuentas, se cambia su estado y se desactivan reseñas. El acceso requiere una cuenta con permisos de administrador.

**Motivo:** Cubre los casos de uso del administrador con poco desarrollo y deja más tiempo para las funciones que usa el público. Lo usan pocas personas y para tareas puntuales, por lo que un panel con diseño propio no justificaba el esfuerzo.

### Un administrador no puede ampliar sus permisos

**Decisión:** Quien administra usuarios no puede modificar sus propios permisos ni editar a otros administradores. Esas acciones quedan reservadas al superusuario. Tampoco ve las cuentas de los superusuarios en el listado.

**Motivo:** Con la configuración original, alguien con permiso para editar usuarios podía convertirse en superusuario o cambiar la contraseña de otro administrador. La falla se encontró al revisar la seguridad del sistema. Con el cambio, cada administrador conserva solo las facultades que necesita para su tarea.

## Arquitectura y aspectos transversales

### Tareas pesadas en segundo plano

**Decisión:** El envío de correos, el cálculo de embeddings y la sincronización nocturna se ejecutan con Celery, fuera del pedido del usuario. El servidor anota la tarea en una cola y responde enseguida, mientras otro proceso la toma y la completa.

**Motivo:** El usuario no espera a servicios externos, y las tareas que fallan pueden reintentarse. En la primera versión, por ejemplo, el embedding se calculaba mientras el usuario esperaba, y una demora de ese cálculo frenaba al catálogo. Al separarlo, una falla en estas tareas no interrumpe la navegación.

### Accesibilidad como criterio de diseño

**Decisión:** La interfaz toma como referencia las pautas WCAG 2.1, nivel AA. Contempla el uso con teclado y con lector de pantalla, el contraste de los textos y botones de al menos 44 píxeles en celulares. Las pantallas principales se controlan con una herramienta automática que busca incumplimientos de esas pautas.

**Motivo:** La plataforma está dirigida a un público general, y estos criterios facilitan su uso a personas con distintas capacidades y dispositivos. Tenerlos en cuenta desde el diseño resulta más simple que corregir las pantallas una vez terminadas, y las pruebas automáticas ayudan a detectar problemas cuando algo cambia.
