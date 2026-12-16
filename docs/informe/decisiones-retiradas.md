# Decisiones retiradas del documento (16/12/2026)

### Identificación de cuentas de Google

Decisión: El sistema reconoce una cuenta de Google por su identificador permanente y no por el correo. Para crear una cuenta nueva, exige que Google haya verificado ese correo. El servidor comprueba la firma de los datos que envía Google antes de aceptarlos.

Motivo: El correo de una persona puede cambiar, mientras que el identificador que asigna Google se mantiene. Así, si un usuario cambia el correo de su cuenta de Google, sigue ingresando a la misma cuenta de FilmAI. Exigir un correo verificado impide crear una cuenta con una dirección ajena.

### El ingreso no revela qué cuentas existen

Decisión: El inicio de sesión muestra un único mensaje ante cualquier credencial incorrecta, y la recuperación de contraseña responde lo mismo exista o no la cuenta. Quien se equivoca no sabe si el error estuvo en el correo o en la contraseña.

Motivo: Dificulta que un tercero averigüe qué correos están registrados. Por la misma razón, que una cuenta está pendiente o dada de baja solo se informa si la contraseña es correcta. Con una lista de correos registrados, un atacante podría concentrar sus intentos en cuentas reales o enviar mensajes engañosos a sus dueños.

### Las cuentas sin confirmar vencen

Decisión: El enlace de confirmación dura 24 horas. Si la cuenta no se confirma, el correo y el nombre de usuario vuelven a quedar disponibles. Pedir que se reenvíe el correo no extiende el plazo. Una tarea diaria elimina las cuentas vencidas.

Motivo: Sin este vencimiento, registrar un correo ajeno lo habría bloqueado para siempre. Su verdadero dueño no habría podido crear una cuenta, aunque nunca hubiera confirmado la otra. También evita que se acumulen cuentas sin uso en la base.

### Una única entidad Usuario

Decisión: Persona, Usuario y Administrador se unificaron en una sola entidad. El administrador es un usuario con permisos adicionales. El estado de la cuenta (pendiente, activa o baja) también se guarda en esa entidad y determina si puede ingresar.

Motivo: La separación inicial no respondía a ninguna necesidad concreta y complicaba la integración con el sistema de usuarios de Django. Con una sola entidad, los datos de una persona están en un único lugar y cambiarle el rol no exige crear otra cuenta.

### País obligatorio en la cuenta

Decisión: El país se pide al registrarse y puede cambiarse desde el perfil. Con ese dato, la ficha muestra en qué plataformas está disponible cada título. Las opciones se agrupan según se trate de suscripción, acceso gratuito, alquiler o compra. Esta sección requiere iniciar sesión.

Motivo: La oferta de las plataformas de streaming cambia según el país. Al principio se deducía del navegador, pero el resultado no era confiable y solía terminar en Estados Unidos, con plataformas que no correspondían. Pedir el dato asegura que la información le sirva a cada usuario.

### Un solo camino para guardar títulos

Decisión: Toda película o serie se guarda mediante una misma operación, tanto si la origina una lista, una calificación o una tarea automática. Se identifica por su número de TMDB y su tipo. Gracias a esto, un título puede calificarse o agregarse a una lista aunque nadie haya abierto antes su ficha.

Motivo: TMDB repite números entre películas y series. Centralizar el guardado evita duplicados y reglas distintas en cada parte del sistema. Si dos usuarios agregan el mismo título al mismo tiempo, el sistema conserva un solo registro y ambos lo comparten.

### Cumplimiento de los términos de TMDB

Decisión: La aplicación muestra el logo y el aviso exigidos por TMDB, y renueva los datos guardados antes de los 180 días. Una tarea nocturna empieza a renovarlos a los 150 días y reparte el trabajo entre varias noches. También se muestra el crédito a JustWatch, que aporta los datos de las plataformas.

Motivo: Son condiciones de uso del servicio que provee el catálogo. Como el catálogo depende de ese servicio, incumplirlas pondría en riesgo toda la aplicación. La renovación anticipada deja un margen de 30 días por si la tarea nocturna falla, y además evita mostrar información desactualizada.

### Conservar la actividad sobre títulos eliminados

Decisión: Si TMDB elimina un título que algún usuario calificó o agregó a una lista, se borra su contenido pero se mantiene el registro. El usuario ve «Título no disponible» junto con su nota y su reseña. El sistema lo aplica cuando TMDB informa la ausencia del título en dos noches distintas. Si nadie lo usaba, se borra por completo, y si TMDB lo repone, se recupera.

Motivo: Cumple los términos de TMDB sin que el usuario pierda su actividad. Las calificaciones y las reseñas pertenecen a quien las hizo, y no deberían desaparecer por una decisión de un servicio externo. Se esperan dos noches para no reaccionar ante una falla momentánea.

### Orden propio para los resultados de búsqueda

Decisión: Al buscar por texto, los resultados se ordenan combinando la cantidad de votos y la popularidad de cada título, y se descartan los de muy baja relevancia. Los filtros por género y nota también los aplica el sistema, porque TMDB no los tiene en cuenta en ese tipo de búsqueda.

Motivo: El orden original de TMDB ubicaba en los primeros lugares títulos sin ningún voto. Ningún criterio alcanzaba por sí solo: los votos relegaban los estrenos esperados, que todavía no los tienen, y la popularidad daba resultados poco estables. La combinación ubica arriba los títulos que el usuario probablemente busca.

### Cuatro listas predeterminadas más las personalizadas

Decisión: Toda cuenta nace con Favoritos, Pendientes, Viendo y Vistas. Además, el usuario puede crear listas propias. Las predeterminadas se crean junto con la cuenta y no pueden eliminarse. Las propias pueden renombrarse, reordenarse y borrarse.

Motivo: Los usos habituales están disponibles desde el primer ingreso, y las listas propias cubren cualquier otra forma de organización. Que las predeterminadas existan siempre permite, además, que otras partes del sistema se apoyen en ellas. Por ejemplo, calificar agrega el título a Vistas y las recomendaciones excluyen lo que está allí.

### Favoritos es independiente del estado

Decisión: Marcar un título como favorito no cambia su estado de visualización, y cambiar el estado no lo quita de Favoritos. Un mismo título puede ser favorito y estar pendiente, en curso o visto.

Motivo: Favoritos expresa una preferencia, mientras que el estado indica en qué punto está el usuario con ese título. Si fuera un estado más, marcar una película como favorita obligaría a quitarla de Vistas, y se perdería uno de los dos datos.

### Límites de cantidad en las listas personalizadas

Decisión: Cada usuario puede crear hasta 100 listas personalizadas, con un máximo de 1.000 títulos en cada una. Al llegar al límite, el sistema se lo informa. El tope de títulos no rige en las listas predeterminadas.

Motivo: Previene un uso abusivo del almacenamiento con valores muy superiores a los de un uso normal. Sin un límite, una sola cuenta podría crear datos de forma automática y afectar al resto. Las predeterminadas quedan afuera porque calificar agrega títulos a Vistas, y un tope podría impedir una calificación.

### Calificación obligatoria y texto opcional

Decisión: Para opinar sobre un título alcanza con una nota entera del 1 al 10. La reseña escrita es opcional. Puede agregarse más tarde, y también borrarse sin perder la calificación.

Motivo: Permite opinar a quien no quiere escribir y, aun así, aporta información para las recomendaciones. Exigir un texto habría reducido la cantidad de calificaciones, que son la base de las sugerencias del inicio y del contexto del chatbot.

### Una sola calificación por usuario y título

Decisión: Cada usuario tiene una única calificación por título, que puede modificar cuando quiera. La base de datos garantiza esa regla. La reseña depende de esa calificación, por lo que tampoco puede haber más de una por título.

Motivo: Evita que una persona pese más de una vez. Al estar en la base, la regla se cumple incluso si llegan dos pedidos al mismo tiempo. Como la opinión de una persona puede cambiar con el tiempo, se optó por editar la calificación existente en lugar de acumular varias.

### El texto de una reseña moderada queda bloqueado

Decisión: Mientras una reseña está moderada, su autor no puede editar ni borrar el texto. Sí puede cambiar la calificación. Si el administrador reactiva la reseña, el autor recupera el control del texto.

Motivo: El autor podía eludir la moderación borrando el texto y escribiéndolo de nuevo. Con el bloqueo, la decisión del administrador se mantiene hasta que él mismo la revierta. La nota queda libre porque lo que se modera es el contenido escrito, no la opinión sobre el título.

### Embeddings calculados localmente

Decisión: Los embeddings se generan con BGE-M3, un modelo abierto que se ejecuta en la infraestructura del proyecto mediante Ollama. Cada embedding resume el título, los géneros, la dirección, el elenco, las palabras clave y la sinopsis.

Motivo: No tiene costo por uso y es multilingüe: relaciona una consulta en español con una sinopsis en inglés. Esto último era indispensable, porque las sinopsis se guardan en inglés y los usuarios también escriben en español. Además, el catálogo puede crecer sin depender del cupo de un servicio externo.

### Tiempo y uso limitados

Decisión: Cada respuesta tiene un plazo de 25 segundos, y el sistema reserva una parte para redactar el cierre. El usuario puede tener una respuesta en curso a la vez y enviar 20 mensajes por hora. Mientras el chatbot responde, el botón de enviar se convierte en «Cancelar».

Motivo: Acota la espera y controla el gasto en el proveedor del modelo. Cada mensaje tiene un costo y, sin un límite, un solo usuario podría agotar el presupuesto. La reserva de tiempo permite responder con lo que se encontró hasta ese momento en lugar de terminar con un error.

### Bloqueo del ingreso al panel

Decisión: Después de 10 intentos fallidos desde una misma dirección IP, el ingreso al panel de administración se bloquea durante 60 minutos. El límite es propio del panel y se suma a los que ya tiene el inicio de sesión de la aplicación.

Motivo: Una cuenta administradora da acceso a los datos de otros usuarios, por lo que requiere una protección más estricta que el ingreso común. El bloqueo vuelve impracticable probar contraseñas de forma automática, porque después de cada tanda hay que esperar una hora.

### Errores identificados por código

Decisión: El servidor no envía mensajes de error redactados, sino un código. La interfaz lo traduce al idioma del usuario. Todos los códigos pertenecen a un catálogo común, y cada error indica además a qué campo del formulario corresponde.

Motivo: Mantiene los mensajes consistentes en ambos idiomas y permite corregir un texto sin modificar el servidor. También separa responsabilidades: el servidor informa qué ocurrió y la interfaz decide cómo explicarlo.

### Dos proveedores de correo

Decisión: Los correos se envían con Resend. Si no puede tomar un mensaje, el sistema lo envía con Brevo. El cambio es automático y el usuario no lo percibe. Si ninguno de los dos responde, el sistema vuelve a intentarlo durante un tiempo.

Motivo: La confirmación de la cuenta depende de un correo, por lo que una falla del proveedor impediría completar el registro. Lo mismo ocurre con la recuperación de la contraseña. Con un segundo proveedor, una interrupción del primero no deja a los usuarios sin acceso.

## Segunda tanda

### Catálogo y reseñas visibles sin cuenta

Decisión: Cualquier visitante puede recorrer el catálogo, abrir fichas y leer reseñas. La cuenta se pide para calificar, escribir reseñas, tener listas o usar el chatbot. Cuando un visitante intenta usar una de esas funciones, el sistema lo invita a ingresar.

Motivo: Permite conocer la plataforma antes de registrarse y reserva la sesión para lo que pertenece a cada usuario. Pedir una cuenta desde el principio sería una barrera para quien solo quiere consultar una película. Además, las reseñas publicadas llegan a más lectores.

### Sesión que se renueva sola

Decisión: El acceso dura 8 horas y se renueva automáticamente. La sesión vence después de 7 días sin uso. Si ya no puede renovarse, el sistema avisa que venció y, después del ingreso, devuelve al usuario a la página en la que estaba.

Motivo: En la primera versión, el sistema expulsaba al usuario a las 8 horas sin explicación, aunque estuviera usando la aplicación. Renovar la sesión en segundo plano evita esa interrupción. El vencimiento por falta de uso protege a quien deja su cuenta abierta en un dispositivo que ya no utiliza.

### Las cuentas locales no se vinculan solas con Google

Decisión: Si alguien intenta ingresar con Google y ese correo ya tiene una cuenta con contraseña, el sistema le pide ingresar con su contraseña. La cuenta original no se modifica.

Motivo: Evita unir dos formas de acceso sin que el titular de la cuenta lo confirme. Que dos cuentas compartan el correo no alcanza para asegurar que pertenecen a la misma persona. Ante la duda, el sistema prioriza la seguridad de la cuenta que ya existe.

### Límites de correos por destinatario, nunca globales

Decisión: El registro, el reenvío de la confirmación y la recuperación de contraseña tienen un máximo de pedidos por correo y por dirección IP. Por ejemplo, la recuperación de contraseña admite 5 pedidos diarios para un mismo correo.

Motivo: Evita que se use la plataforma para enviar mensajes repetidos a una persona y protege el cupo de los proveedores de correo. Se evitó un límite global para todo el sistema porque un atacante podría agotarlo a propósito y dejar a los demás sin poder registrarse. Al contar por separado, el abuso de uno no afecta al resto.

### Cambiar la contraseña cierra todas las sesiones

Decisión: Al cambiar o restablecer la contraseña se cierran las sesiones en todos los dispositivos y se avisa al usuario por correo. También se cierra la sesión del dispositivo desde el que se hizo el cambio, y la pantalla lo advierte antes de confirmar.

Motivo: Si otra persona había accedido a la cuenta, pierde el acceso en ese momento. De lo contrario, cambiar la contraseña no serviría para recuperar el control, porque el intruso conservaría su sesión abierta. El aviso por correo permite detectar un cambio que el titular no hizo.

### Sincronización nocturna de lo que cambió

Decisión: Cada noche, una tarea consulta qué títulos informó TMDB como modificados y actualiza los que están en la base propia. La misma tarea incorpora títulos nuevos. Como control adicional, vuelve a pedir los que llevan 90 días sin actualizarse.

Motivo: Mantiene los datos al día con pocas consultas y fuera del horario de mayor uso. En la primera versión, cada título se actualizaba a los 30 días, lo que repetía unas 300 consultas por noche sin saber si algo había cambiado. Consultar primero la lista de cambios evita ese trabajo.

### Un mismo motor para títulos parecidos

Decisión: La ficha muestra títulos parecidos y las listas reciben sugerencias mediante el mismo mecanismo, basado en la búsqueda por significado. Para el motor, una ficha equivale a una lista de un solo título. Si la base propia no tiene suficientes títulos cercanos, se completa con recomendaciones de TMDB.

Motivo: Reutiliza la lógica y mantiene un criterio común. En la ficha, los parecidos dependen del título y se ven también sin sesión. En las listas, las sugerencias parten del conjunto de títulos que reunió el usuario, de modo que una lista temática recibe propuestas acordes a su tema.

### Listas privadas y reseñas públicas

Decisión: Cada usuario ve únicamente sus propias listas. Las reseñas, en cambio, pueden leerlas todos los visitantes. Leerlas no requiere una cuenta, pero escribirlas sí.

Motivo: Las listas son una herramienta de organización personal, mientras que una reseña se escribe para compartir una opinión. Lo que una persona tiene pendiente o está viendo es información sobre sus hábitos, y no necesita publicarse para que la plataforma funcione.

### Calificar marca el título como visto

Decisión: Al calificar un título, el sistema lo pasa a Vistas. Si el usuario borra la calificación, sale de esa lista. También es posible marcar un título como visto sin calificarlo.

Motivo: Antes, una ficha podía mostrar la nota del usuario y, a la vez, indicar que no había visto el título. Quien califica un título normalmente ya lo vio, así que el sistema le ahorra un paso. Esto también mejora las recomendaciones, que excluyen lo que el usuario ya conoce.

### Tarjetas vinculadas al texto

Decisión: El modelo señala cada título recomendado con un marcador numerado. El sistema lo reemplaza por el nombre y agrega la tarjeta correspondiente. Cada respuesta muestra hasta tres tarjetas, con un enlace a la ficha del título.

Motivo: El texto y las tarjetas salen del mismo dato, por lo que no se contradicen. En versiones anteriores, el modelo a veces recomendaba un título en el texto y no mostraba su tarjeta. Los marcadores resolvieron ese problema sin sumar otra consulta al modelo y sin perder la respuesta en tiempo real.

### Moderar desactiva la reseña, no la borra

Decisión: El administrador desactiva una reseña y esta deja de verse en la comunidad. Su autor todavía puede verla. El administrador puede desactivar varias a la vez y volver a activarlas cuando corresponda.

Motivo: La decisión puede revertirse y la calificación asociada se conserva. Un borrado definitivo no permitiría corregir un error de moderación ni revisar después qué se había publicado. Por eso, el panel tampoco ofrece la opción de borrar reseñas.

### Interfaz y servidor separados

Decisión: La interfaz se desarrolló con Next.js y el servidor con Django. Ambos se comunican por una API documentada con OpenAPI, un formato estándar que describe cada operación. Esa descripción se genera a partir del código del servidor y se guarda junto con el proyecto.

Motivo: El contrato común permite desarrollar y probar cada parte por separado. Cada integrante podía avanzar en un módulo sabiendo de antemano qué datos iba a recibir y cuáles debía enviar. Además, las reglas de negocio quedan concentradas en el servidor, sin depender de la pantalla desde la que se usan.

### Aplicación en inglés y español

Decisión: La interfaz, los correos y el contenido del catálogo están disponibles en ambos idiomas, con inglés por defecto. El idioma elegido se guarda en la cuenta. Sin sesión, se usa el idioma elegido en las pantallas públicas o el del navegador. Si TMDB no tiene la traducción de un dato, se muestra en inglés.

Motivo: Amplía el público de la plataforma más allá de los usuarios de habla hispana. Como TMDB ofrece títulos, sinopsis y pósters en varios idiomas, la traducción podía alcanzar también al catálogo y no solo a los botones y menús.

### Rendimiento medido con volumen realista

Decisión: Los tiempos de respuesta se midieron con la base poblada con unos 10.500 títulos, 500 cuentas y 20.000 calificaciones generadas para la prueba. Se simularon las acciones habituales: buscar, explorar con filtros, abrir fichas, consultar listas y revisar reseñas.

Motivo: Con pocos datos, cualquier consulta parece rápida. En la medición con la caché vacía, 206 de 207 pedidos tardaron menos de 2 segundos, cuando el requerimiento exigía el 90 %. Repetidos esos pedidos con la caché cargada, y también con diez usuarios simultáneos, ninguno superó ese tiempo. La medición se hizo sobre el servidor, en el entorno de desarrollo.
