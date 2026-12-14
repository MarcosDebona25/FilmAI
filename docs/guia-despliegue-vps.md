# Guía de despliegue de FilmAI en un VPS

> Guía de trabajo para subir FilmAI a un servidor propio para la presentación del **viernes 18/12/2026**.
> Vive poco (se borra después de presentar), pero se arma **como un despliegue serio**, para aprender cómo es uno de verdad.
> Escrita el 13/12/2026. Cualquier duda sobre un paso, preguntá citando el número de sección (por ejemplo «4.3»).

---

## Índice

0. [Cómo usar esta guía](#0-cómo-usar-esta-guía)
1. [El panorama: qué vamos a construir](#1-el-panorama-qué-vamos-a-construir)
2. [Las decisiones y por qué](#2-las-decisiones-y-por-qué)
3. [Calendario](#3-calendario)
4. [Etapa 0 · Cuentas y clave SSH](#4-etapa-0--cuentas-y-clave-ssh)
5. [Etapa 1 · El servidor: crearlo y blindarlo](#5-etapa-1--el-servidor-crearlo-y-blindarlo)
6. [Etapa 2 · Cambios en el repo para producción](#6-etapa-2--cambios-en-el-repo-para-producción)
7. [Etapa 3 · Dominio y DNS](#7-etapa-3--dominio-y-dns)
8. [Etapa 4 · Primer despliegue](#8-etapa-4--primer-despliegue)
9. [Etapa 5 · Datos: catálogo y modelo de Ollama](#9-etapa-5--datos-catálogo-y-modelo-de-ollama)
10. [Etapa 6 · Servicios externos: Google y correos](#10-etapa-6--servicios-externos-google-y-correos)
11. [Etapa 7 · Backups (y probar que sirven)](#11-etapa-7--backups-y-probar-que-sirven)
12. [Etapa 8 · Monitoreo](#12-etapa-8--monitoreo)
13. [Cómo actualizar la app ya desplegada](#13-cómo-actualizar-la-app-ya-desplegada)
14. [Checklist antes de presentar](#14-checklist-antes-de-presentar)
15. [Después de presentar: bajar todo](#15-después-de-presentar-bajar-todo)
16. [Si algo falla](#16-si-algo-falla)
17. [Glosario](#17-glosario)

---

## 0. Cómo usar esta guía

- **Se sigue en orden.** Cada etapa supone que la anterior está terminada.
- Los bloques de código se copian tal cual, salvo lo que está entre `<ángulos>`: eso lo reemplazás vos (por ejemplo `<IP>` es la IP de tu servidor).
- En los comandos, **dónde se corre** importa. Cada bloque dice al principio:
  - `# en tu PC (WSL)`: en tu terminal de siempre.
  - `# en el servidor`: después de entrar por SSH.
- Usamos **`filmai.dev`** como dominio de ejemplo. Cambialo por el que reclames.
- Los cuadros **«Por qué»** explican la decisión. Si los salteás, la guía igual funciona, pero no aprendés lo que vinimos a aprender.
- Las secciones marcadas **(SERIO)** no hacen falta para que la demo funcione. Están para aprender cómo se hace en un despliegue real. Si el jueves no llegamos, se recortan sin romper nada.

---

## 1. El panorama: qué vamos a construir

### 1.1 El recorrido de un pedido

Cuando alguien escribe `https://filmai.dev` en el navegador, pasa esto:

```
  Navegador
     │  1. «¿Qué IP tiene filmai.dev?»
     ▼
  DNS (Name.com) ───► responde: 5.75.x.x  (la IP de tu servidor)
     │
     │  2. Conexión HTTPS al puerto 443 de esa IP
     ▼
┌──────────────────────── Servidor (VM en Hetzner, Ubuntu) ────────────────────────┐
│  Firewall: solo deja pasar los puertos 22 (SSH), 80 (HTTP) y 443 (HTTPS)          │
│                                                                                    │
│   ┌────────┐   /api/*, /admin/*   ┌─────────────┐     ┌──────────┐                 │
│   │ Caddy  │ ───────────────────► │  backend    │ ──► │ Postgres │ (db)            │
│   │ :80    │                      │  Django +   │     └──────────┘                 │
│   │ :443   │   /static/*          │  uvicorn    │ ──► ┌──────────┐                 │
│   │        │ ──► archivos         └─────────────┘     │  Redis   │                 │
│   │        │     estáticos              ▲             └──────────┘                 │
│   │        │   todo lo demás            │ SSR              ▲                       │
│   │        │ ───────────────────► ┌─────────────┐          │                       │
│   └────────┘                      │  frontend   │   ┌──────────────┐               │
│                                   │  Next.js    │   │ celery-worker│ ──► Ollama    │
│                                   └─────────────┘   │ celery-beat  │    (bge-m3)   │
│                                                     └──────────────┘               │
└────────────────────────────────────────────────────────────────────────────────────┘
          Todos los contenedores hablan entre sí por la red interna de Docker.
          Desde internet solo se llega a Caddy.
```

### 1.2 Qué hace cada pieza

| Pieza | Qué hace | ¿Está en desarrollo? |
|---|---|---|
| **DNS** | Traduce el nombre `filmai.dev` a la IP del servidor, como una guía telefónica | No (usás `localhost`) |
| **Firewall** | Decide qué puertos se pueden alcanzar desde internet | No |
| **Caddy** | La única puerta de entrada. Recibe todo, maneja HTTPS y reparte cada pedido al contenedor que corresponde. Se llama *proxy inverso* | **No, es nuevo** |
| **frontend** | Next.js, pero compilado para producción (`next build` + `node server.js`) | Sí, pero en modo dev |
| **backend** | Django, servido por **uvicorn** en vez de `runserver`/daphne de desarrollo | Sí, en modo dev |
| **db, redis, celery-worker, celery-beat, ollama** | Lo mismo que en desarrollo | Sí |

### 1.3 Desarrollo vs. producción: qué cambia y por qué

| Aspecto | Desarrollo (hoy) | Producción | Por qué |
|---|---|---|---|
| Código | Montado como volumen (`./backend:/app`), se recarga solo | **Copiado dentro de la imagen** | En producción no editás código en caliente: la imagen es una foto fija y reproducible |
| Frontend | `next dev`: compila cada página al pedirla, 2 GB de RAM | `next build` una vez, después `node server.js` con unos 200 MB | El modo dev es lento, gasta memoria y muestra errores detallados a cualquiera |
| Backend | Servidor de desarrollo (daphne vía `runserver`) | **uvicorn** con 2 procesos | Los servidores de desarrollo no están hechos para tráfico real ni para seguridad |
| `DEBUG` | `True` | **`False`** | Con `True`, un error muestra a cualquiera el código, las variables y la configuración |
| Puertos | 3000, 8000 y 5432 abiertos en tu PC | **Solo 80 y 443, y solo para Caddy** | Cada puerto abierto es una puerta más para atacar |
| HTTPS | No | **Sí, obligatorio** | Sin HTTPS, las contraseñas y cookies viajan en texto plano |
| Reinicio | Nada arranca solo (decisión del 24/10 por la memoria de WSL) | `restart: unless-stopped` | Si el servidor se reinicia o un contenedor se cae, tiene que volver solo |
| Secretos | `.env` en tu PC | `.env.prod` **solo en el servidor**, con claves nuevas | Las claves de desarrollo pueden haber quedado en logs o capturas |

---

## 2. Las decisiones y por qué

| Decisión | Elegimos | Alternativas descartadas | Por qué |
|---|---|---|---|
| Dónde | **Hetzner Cloud**, cobro por hora | Azure for Students (no verificó la UTN), Oracle Free (registro difícil), Heroku (no es un VPS) | Una semana cuesta un par de euros, la creación es inmediata y es un VPS «puro»: aprendés todo desde abajo |
| Tamaño | **x86, 4 vCPU, 8 GB** (plan CX33 o el equivalente que ofrezca la ubicación) | 4 GB | Entra todo sin recortar, Ollama incluido, y el `next build` tiene memoria de sobra. Para una semana, la diferencia de precio es mínima |
| Procesador | **x86** (Intel/AMD) | ARM (planes CAX, más baratos) | Todas nuestras imágenes andan en x86 sin sorpresas. En ARM casi todas también, pero no vale la pena el riesgo esta semana |
| Ubicación | **Ashburn (EE. UU.)** si tiene el plan; si no, Alemania o Finlandia | — | Ashburn está más cerca de Argentina (unos 130 ms contra unos 230 ms). Igual en Europa anda bien |
| Sistema operativo | **Ubuntu 24.04 LTS** | Debian, otras | LTS = 5 años de parches de seguridad, y casi todos los tutoriales lo usan |
| Cómo se corre | **Docker Compose** | Kubernetes, instalar todo «a mano» | Ya lo conocés del desarrollo. Kubernetes es para muchos servidores y sería exagerado |
| Proxy y HTTPS | **Caddy** | Nginx + Certbot | Caddy saca y renueva solo el certificado HTTPS, con un archivo de configuración de 15 líneas. Nginx es igual de bueno, pero el certificado se configura aparte |
| Servidor del backend | **uvicorn** | daphne, gunicorn | El chat transmite con SSE, que necesita ASGI. Ya estaba decidido en `docs/05`, sección 6 |
| Dominio | **`.dev` de Name.com** del Student Pack (si no está libre, `.app`) | `.me` de Namecheap, `.tech`, IP pelada | Gratis un año, y es la terminación que mejor encaja con un proyecto de software. Hace posible el HTTPS (Let's Encrypt no da certificados para IPs) y los correos que no caen en spam. Con `.dev`, el HTTPS es obligatorio desde fábrica (4.2) |
| Backups fuera del servidor | **Backblaze B2** (10 GB gratis) con `rclone` | Object Storage de Hetzner | Un backup en el mismo servidor muere con el servidor. B2 tiene una capa gratis; con `rclone` el destino se cambia en una línea |
| Errores | **Sentry** (gratis con el Student Pack) | GlitchTip, logs a mano | Ya estaba en la lista de pendientes de `docs/05`. Con *Crons* también resuelve el aviso de la sync diaria |
| Disponibilidad | **UptimeRobot** (plan gratis) | Better Stack, healthchecks.io | Mira el sitio desde afuera cada 5 minutos y te manda un correo si se cae |

---

## 3. Calendario

**Meta: todo listo el miércoles 16 a la noche.** El jueves es para practicar la presentación. Si Marcos toma el PR de producción (6) mientras Gonza arma el servidor (4, 5 y 7), los dos frentes avanzan en paralelo y no dependen uno del otro hasta la etapa 8.

| Día | Etapas | Resultado al final del día |
|---|---|---|
| **Lun 14** | 4, 5 y 7 · en paralelo, 6 | A primera hora: cuenta de Hetzner, dominio, verificación del dominio en Resend y pantalla de consentimiento de Google (10), porque todo eso tiene esperas ajenas. Después, servidor creado y blindado, con Docker, y el DNS propagándose. El PR de producción, empezado |
| **Mar 15** | 6, 8 y 9 | PR mergeado y **FilmAI andando en `https://filmai.dev` con datos.** Desde acá la demo está a salvo |
| **Mié 16** | 10, 11 y 14 | Google y correos andando, un backup diario con un restore probado, y la checklist completa. Lo que sobre de la 12 (Sentry, monitoreo), si da el tiempo |
| **Jue 17** | — | Práctica de la presentación. Sin cambios en el servidor, salvo un arreglo urgente |
| **Vie 18** | — | Presentación. Después, la sección 15 |

**Si nos atrasamos, se recorta en este orden** (lo primero es lo que menos se pierde):

1. Despliegue continuo con GitHub Actions (13, extra).
2. UptimeRobot y healthchecks.io (12.2 y 12.3).
3. Sentry (12.1).
4. La segunda cerradura del admin en Caddy (6.4).
5. El respaldo de Brevo (10.2, paso 3).
6. La copia de los backups fuera del servidor (11.2): queda solo el dump local con su restore probado.

Lo que no se recorta: todo hasta la etapa 9, **el restore probado (11.5)** y la checklist (14).

> **La cuenta de Hetzner va primero que todo.** A veces piden verificar la identidad (foto del documento) antes de dejarte crear servidores, y eso puede tardar.

---

## 4. Etapa 0 · Cuentas y clave SSH

### 4.1 Cuenta de Hetzner

1. Entrá a hetzner.com → **Cloud** → *Sign up*.
2. Completá los datos y el medio de pago (tarjeta o PayPal). Si te pide verificación de identidad, hacela ya.
3. Una vez adentro, creá un **proyecto** llamado `filmai`. Un proyecto es una carpeta que agrupa servidores, firewalls y claves.

> **Por qué cobro por hora:** Hetzner cobra cada hora que el servidor **existe**, con un tope mensual. **Apagado también cobra**, porque el disco y la IP siguen reservados. Para dejar de pagar hay que **borrarlo** (sección 15).

### 4.2 Dominio

1. En education.github.com/pack → **Name.com** → *Get access by connecting your GitHub account on Name.com*.
2. Completá tu cuenta de Name.com **con una dirección postal propia**: el pack avisa que, si la dirección se repite con otra cuenta, el sistema puede tomar el pedido como duplicado y rechazarlo.
3. Buscá el nombre con **`.dev`** y reclamalo. Si no está libre, `.app` tiene las mismas reglas. **Es gratis una sola vez**, así que pensalo antes.
4. En la configuración del dominio, **desactivá la renovación automática** (*Auto Renew*): si quedó una tarjeta cargada, dentro de un año te cobrarían el precio completo.
5. No toques nada más todavía. Los registros DNS se cargan en la etapa 3, cuando tengamos la IP.

> **`.dev` obliga a usar HTTPS, desde fábrica.** `.dev` y `.app` son de Google y están en la **lista de precarga de HSTS**, que viene incluida dentro de todos los navegadores. Es el mismo HSTS de la sección 6.3, pero aplicado a **toda la terminación**: un navegador nunca abre `http://algo.dev`, siempre va directo a `https://`.
>
> Para nosotros no es un problema, porque igual vamos a usar HTTPS. Pero hay una consecuencia práctica: **hasta que Caddy tenga el certificado, el sitio no abre ni para probar.** Por eso el orden de las etapas 3 y 4 (primero el DNS, después levantar Caddy) acá no es una recomendación, es obligatorio.

### 4.3 Tu clave SSH

**Concepto: qué es SSH y por qué una clave.** SSH es la forma de abrir una terminal en otra máquina por internet, cifrada. Se puede entrar con contraseña, pero es mala idea: cualquier servidor público recibe miles de intentos por día de bots que prueban contraseñas.

Una **clave SSH** son dos archivos que van juntos:

- **Clave privada** (`id_ed25519`): queda **solo en tu PC**. Es como la llave de tu casa: nunca se comparte ni se sube a ningún lado.
- **Clave pública** (`id_ed25519.pub`): se copia al servidor. Es como la cerradura: puede verla cualquiera, pero solo abre con tu llave.

Al conectarte, el servidor te desafía con un problema matemático que solo se resuelve teniendo la privada. La privada nunca viaja por la red, así que no hay nada que adivinar ni interceptar.

```bash
# en tu PC (WSL)
ssh-keygen -t ed25519 -C "filmai-vps" -f ~/.ssh/filmai_vps
```

- `-t ed25519`: el tipo de clave. Es el algoritmo moderno recomendado (corto, rápido y seguro).
- `-C`: un comentario para reconocerla.
- `-f`: dónde guardarla. Le damos un nombre propio para no mezclarla con la que usás para GitHub.
- Te pide una **passphrase**: ponele una. Si alguien te roba el archivo, sin la passphrase no le sirve.

Mostrá la pública (la vas a pegar en Hetzner):

```bash
# en tu PC (WSL)
cat ~/.ssh/filmai_vps.pub
```

En Hetzner: proyecto `filmai` → **Security** → **SSH keys** → *Add SSH key* → pegá el contenido → nombre `gonza-wsl`.

---

## 5. Etapa 1 · El servidor: crearlo y blindarlo

### 5.1 Crear el firewall de Hetzner

Hetzner tiene un firewall **fuera** del servidor, en su red. Lo creamos antes que el servidor para que nazca protegido.

Proyecto → **Firewalls** → *Create Firewall* → nombre `filmai-fw`. Reglas de entrada (*Inbound*):

| Protocolo | Puerto | Origen | Para qué |
|---|---|---|---|
| TCP | 22 | Any IPv4, Any IPv6 | SSH |
| TCP | 80 | Any IPv4, Any IPv6 | HTTP (Caddy lo usa para obtener el certificado y redirige a HTTPS) |
| TCP | 443 | Any IPv4, Any IPv6 | HTTPS |
| ICMP | — | Any IPv4, Any IPv6 | Que `ping` responda (útil para diagnosticar) |

Todo lo demás queda **bloqueado**. Las de salida (*Outbound*) se dejan vacías: sin reglas, Hetzner permite toda la salida.

> **Por qué un firewall afuera y otro adentro (5.6):** es *defensa en profundidad*. Si te equivocás en uno, el otro te cubre. Además hay una trampa conocida: **Docker se saltea el firewall de Ubuntu (ufw)** para los puertos que publica. El de Hetzner está afuera de la máquina y Docker no lo puede tocar.

### 5.2 Crear el servidor

Proyecto → **Servers** → *Add Server*:

1. **Location:** Ashburn si ofrece el plan de 8 GB; si no, Nuremberg, Falkenstein o Helsinki.
2. **Image:** Ubuntu 24.04.
3. **Type:** *Shared vCPU* → x86 → el de **8 GB de RAM** (CX33 o el equivalente). Mirá el precio por hora antes de confirmar.
4. **Networking:** IPv4 e IPv6 activados.
5. **SSH keys:** marcá `gonza-wsl`. Así Hetzner no crea contraseña de root y solo se puede entrar con tu clave.
6. **Firewalls:** `filmai-fw`.
7. **Backups:** no. Hacemos los nuestros en la etapa 7, que es lo que queremos aprender.
8. **Name:** `filmai-prod`.

Creá el servidor y anotá la **IPv4** que te muestra. En la guía es `<IP>`.

### 5.3 Primera entrada

```bash
# en tu PC (WSL)
ssh -i ~/.ssh/filmai_vps root@<IP>
```

La primera vez te pregunta si confiás en la *huella* (fingerprint) del servidor. Respondé `yes`. Queda guardada en `~/.ssh/known_hosts`. Si algún día cambia sin que hayas reinstalado nada, SSH te avisa con un cartel grande: puede ser que alguien se esté haciendo pasar por tu servidor.

Para no escribir todo cada vez, agregá esto a `~/.ssh/config` en tu PC:

```
# en tu PC (WSL): archivo ~/.ssh/config
Host filmai
    HostName <IP>
    User gonza
    IdentityFile ~/.ssh/filmai_vps
```

Desde 5.4 en adelante entrás con `ssh filmai`.

### 5.4 Usuario propio en vez de root

**Concepto:** `root` puede hacer cualquier cosa, incluso romper el sistema con un error de tipeo. La práctica estándar es trabajar con un usuario normal y pedir permisos de administrador solo cuando hace falta, con `sudo`. Además, `root` es el primer nombre que prueban los bots.

```bash
# en el servidor (como root)
adduser gonza                       # te pide una contraseña: es para sudo, no para entrar
usermod -aG sudo gonza              # lo agrega al grupo que puede usar sudo
mkdir -p /home/gonza/.ssh
cp /root/.ssh/authorized_keys /home/gonza/.ssh/
chown -R gonza:gonza /home/gonza/.ssh
chmod 700 /home/gonza/.ssh && chmod 600 /home/gonza/.ssh/authorized_keys
```

- `authorized_keys` es la lista de claves públicas que pueden entrar como ese usuario. Copiamos la de root, que es la tuya.
- `chmod 700/600`: SSH **se niega a usar** el archivo si otros usuarios pueden leerlo o escribirlo. Es una protección a propósito.

**Sin cerrar esta terminal**, abrí otra y probá:

```bash
# en tu PC (WSL), en una terminal NUEVA
ssh filmai
sudo whoami      # debe responder: root
```

> **Regla de oro de SSH:** nunca cierres la sesión que funciona hasta comprobar en otra que la nueva configuración te deja entrar. Si te quedás afuera, solo queda la consola web de Hetzner.

### 5.5 Cerrar SSH

Ahora prohibimos entrar como root y entrar con contraseña. Solo vale la clave.

```bash
# en el servidor
sudo tee /etc/ssh/sshd_config.d/99-filmai.conf > /dev/null <<'EOF'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
EOF
sudo sshd -t && sudo systemctl restart ssh
```

- Los archivos de `sshd_config.d/` agregan configuración sin editar el archivo principal. Es más limpio y sobrevive a las actualizaciones.
- `sshd -t` revisa que la configuración no tenga errores **antes** de reiniciar. Si tiene uno y reiniciás igual, el SSH podría no levantar.

Probá de nuevo en otra terminal que `ssh filmai` siga andando, y que `ssh -i ~/.ssh/filmai_vps root@<IP>` ahora **falle**.

### 5.6 Firewall interno (ufw) y fail2ban (SERIO)

```bash
# en el servidor
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status verbose
```

**fail2ban** lee los logs de SSH y, si una IP falla muchas veces seguidas, la bloquea un rato. Con `PasswordAuthentication no` los bots ya no pueden entrar, pero igual llenan los logs. fail2ban los corta y te enseña a leer logs.

```bash
# en el servidor
sudo apt update && sudo apt install -y fail2ban
sudo systemctl enable --now fail2ban
sudo fail2ban-client status sshd     # al rato vas a ver IPs bloqueadas
```

> **Mirá esto a la media hora de crear el servidor:** `sudo journalctl -u ssh --since "1 hour ago" | grep -i invalid | head`. Vas a ver intentos de entrar como `admin`, `test` u `oracle` desde todo el mundo. Así es internet para cualquier servidor público, y por eso hicimos 5.4 y 5.5.

### 5.7 Actualizaciones de seguridad automáticas (SERIO)

```bash
# en el servidor
sudo apt update && sudo apt upgrade -y
sudo apt install -y unattended-upgrades
sudo dpkg-reconfigure -plow unattended-upgrades    # respondé «Yes»
```

Ubuntu instala solo los parches de seguridad todos los días. Si alguno necesita reiniciar, aparece el archivo `/var/run/reboot-required`. En una semana no hace falta reiniciar automáticamente.

### 5.8 Swap y zona horaria

**Swap** es disco usado como memoria de emergencia. Es lentísima, pero si un proceso se pasa de la RAM, el sistema anda lento en vez de matar procesos de golpe. Con 8 GB no debería hacer falta, pero es un seguro barato.

```bash
# en el servidor
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab   # que vuelva tras reiniciar
sudo timedatectl set-timezone America/Argentina/Buenos_Aires
```

La zona horaria hace que los logs y el `cron` de los backups (etapa 7) usen tu hora. Celery ya usa la de Argentina por su cuenta (`CELERY_TIMEZONE` en `settings.py`).

### 5.9 Instalar Docker

Usamos el repositorio oficial de Docker, no el paquete de Ubuntu, que suele estar atrasado:

```bash
# en el servidor
curl -fsSL https://get.docker.com -o get-docker.sh
less get-docker.sh          # leelo por arriba: nunca corras un script bajado sin mirarlo
sudo sh get-docker.sh
sudo usermod -aG docker gonza
```

Salí (`exit`) y volvé a entrar para que el grupo nuevo tome efecto. Después, `docker run --rm hello-world` tiene que andar sin `sudo`.

> **Ojo con el grupo `docker`:** estar en ese grupo equivale a ser root, porque con Docker podés montar cualquier carpeta del sistema. Está bien para tu usuario, pero nunca se lo des a un usuario de servicio.

**Rotación de logs (SERIO).** Por defecto, Docker guarda los logs de cada contenedor **sin límite**. En un servidor que corre semanas, eso llena el disco. Limitamos a 3 archivos de 10 MB por contenedor:

```bash
# en el servidor
sudo tee /etc/docker/daemon.json > /dev/null <<'EOF'
{
  "log-driver": "json-file",
  "log-opts": { "max-size": "10m", "max-file": "3" }
}
EOF
sudo systemctl restart docker
```

✅ **Fin de la etapa 1:** el servidor solo acepta tu clave, tiene dos firewalls, se parchea solo y tiene Docker listo.

---

## 6. Etapa 2 · Cambios en el repo para producción

Esto se hace **en tu PC**, en una rama (`feat/despliegue-prod`), con PR y CI como siempre. Los fragmentos de abajo son **el borrador**: los implementamos juntos y ahí ajustamos detalles. Lo importante es que entiendas qué es cada pieza.

### 6.1 Frontend: imagen de producción

**Concepto: build multi-etapa.** Para compilar Next.js hacen falta todas las dependencias de desarrollo (TypeScript, Tailwind, etc.). Para *correrlo* compilado alcanza con mucho menos. Un Dockerfile multi-etapa usa una imagen para compilar y copia **solo el resultado** a una imagen final limpia. La imagen final pasa de más de 1 GB a unos 200 MB.

**Concepto: `output: "standalone"`.** Es una opción de Next.js que arma una carpeta con un `server.js` y únicamente las dependencias que de verdad se usan. Se agrega en `frontend/next.config.ts`:

```ts
const nextConfig: NextConfig = {
  output: "standalone",
  // ...lo que ya está
};
```

Nuevo archivo `frontend/Dockerfile.prod`:

```dockerfile
# ---- Etapa 1: dependencias ----
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
# --ignore-scripts: el "prepare" del package.json instala husky (hooks de git)
# y falla dentro de la imagen, que no tiene repositorio git.
RUN npm ci --ignore-scripts

# ---- Etapa 2: compilación ----
FROM node:22-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# Las NEXT_PUBLIC_* se escriben DENTRO del JavaScript al compilar (ver abajo).
ARG NEXT_PUBLIC_API_URL
ARG NEXT_PUBLIC_GOOGLE_CLIENT_ID
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL \
    NEXT_PUBLIC_GOOGLE_CLIENT_ID=$NEXT_PUBLIC_GOOGLE_CLIENT_ID \
    NEXT_TELEMETRY_DISABLED=1
RUN npm run build

# ---- Etapa 3: imagen final ----
FROM node:22-alpine AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN addgroup -S app && adduser -S app -G app
COPY --from=build /app/public ./public
COPY --from=build --chown=app:app /app/.next/standalone ./
COPY --from=build --chown=app:app /app/.next/static ./.next/static
USER app
EXPOSE 3000
CMD ["node", "server.js"]
```

> **La trampa de `NEXT_PUBLIC_*`:** estas variables **no se leen al arrancar**, se **pegan dentro del código** al hacer `npm run build`. Por eso van como `ARG` en la etapa de compilación. Si cambiás `NEXT_PUBLIC_API_URL`, hay que **reconstruir** la imagen; reiniciar el contenedor no alcanza. En cambio `API_URL_INTERNA` (la que usa el servidor de Next para hablar con el backend por la red de Docker) sí se lee al arrancar.
>
> **`USER app`:** el proceso corre como un usuario sin privilegios. Si alguien encontrara una falla en Next, quedaría encerrado en un usuario que no puede hacer casi nada.

También agregamos `frontend/.dockerignore` (`node_modules`, `.next`, `test-results`, `e2e`, …), para no mandarle a Docker cientos de MB que la imagen no usa.

### 6.2 Backend: uvicorn y archivos estáticos

**uvicorn.** Se agrega `uvicorn[standard]` a `backend/requirements.txt` y en producción el backend corre:

```
uvicorn filmai.asgi:application --host 0.0.0.0 --port 8000 --workers 2 --proxy-headers --forwarded-allow-ips="*"
```

- `--workers 2`: dos procesos de Python atendiendo en paralelo. Si uno se cuelga con un pedido lento, el otro sigue.
- `--proxy-headers`: le dice a uvicorn que confíe en las cabeceras `X-Forwarded-*` que agrega Caddy (sección 6.4). Sin eso, Django vería todos los pedidos como si vinieran de Caddy y por HTTP.
- `--forwarded-allow-ips="*"`: confía en esas cabeceras venga de donde venga. Es seguro **solo porque el puerto 8000 no está publicado**: al backend únicamente llega Caddy.

**Archivos estáticos.** El admin de Django tiene su propio CSS y JS. Con `DEBUG=True` Django los sirve solo, pero con `DEBUG=False` **deja de hacerlo** a propósito: servir archivos es trabajo para un servidor web, no para Python. Entonces:

1. En `settings.py` se agrega `STATIC_ROOT = BASE_DIR / "staticfiles"`.
2. Al arrancar, `python manage.py collectstatic --noinput` junta todos los estáticos en esa carpeta.
3. Esa carpeta es un volumen compartido con Caddy, que los sirve en `/static/`.

### 6.3 Ajustes de seguridad de Django

En `settings.py`, dentro de un `if not DEBUG:` para no romper el desarrollo. Corresponde a la línea «Seguridad» de `docs/05`, sección 6:

```python
if not DEBUG:
    # Caddy recibe HTTPS y le habla a Django por HTTP dentro de la red de Docker.
    # Con esta cabecera, Django sabe que el pedido original era HTTPS.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    # Las cookies solo viajan por HTTPS.
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # HSTS: le dice al navegador «a este sitio, solo por HTTPS, durante N segundos».
    # Arrancamos con 1 hora: si algo sale mal, el navegador lo olvida rápido.
    SECURE_HSTS_SECONDS = config("SECURE_HSTS_SECONDS", default=3600, cast=int)
```

Después Django mismo te dice qué falta:

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py check --deploy
```

`check --deploy` revisa unas 20 configuraciones de seguridad y explica cada advertencia. Es una de las mejores herramientas para aprender qué hace segura a una app Django.

> **Por qué HSTS empieza bajo:** si ponés un año y después el HTTPS se rompe, los navegadores que ya visitaron el sitio **se niegan a entrar** durante un año. Se sube recién cuando todo anda estable. Acá no lo vamos a subir, porque el sitio vive una semana.

**Endpoint de salud (SERIO).** Un `GET /api/salud/` que responde 200 si la base y Redis contestan, y 503 si no. Lo usan Docker (6.5) y UptimeRobot (12.3) para saber si la app está viva *de verdad*, no solo si el proceso existe.

### 6.4 Caddy: el `Caddyfile`

Nuevo archivo `deploy/Caddyfile`:

```caddyfile
filmai.dev {
    encode zstd gzip

    # API y admin → Django
    handle /api/* {
        reverse_proxy backend:8000
    }
    handle /admin/* {
        # Segunda cerradura para el admin (SERIO): usuario y contraseña de Caddy
        # ANTES de llegar al login de Django. Generá el hash con:
        #   docker run --rm caddy:2 caddy hash-password
        basic_auth {
            {$ADMIN_BASIC_USER} {$ADMIN_BASIC_HASH}
        }
        reverse_proxy backend:8000
    }
    # Estáticos de Django (admin)
    handle /static/* {
        root * /srv
        file_server
    }
    # Todo lo demás → Next.js
    handle {
        reverse_proxy frontend:3000
    }
}

# www.filmai.dev → filmai.dev
www.filmai.dev {
    redir https://filmai.dev{uri} permanent
}
```

Qué hace Caddy solo, sin que se lo pidas:

- **Saca el certificado HTTPS** de Let's Encrypt la primera vez que arranca, y lo **renueva** antes de que venza (duran 90 días).
- **Redirige HTTP → HTTPS**: si alguien entra por `http://`, lo manda a `https://`.
- **Agrega las cabeceras `X-Forwarded-For` y `X-Forwarded-Proto`**, que leen uvicorn y Django (6.2 y 6.3).
- **No retiene el streaming del chat:** cuando la respuesta es `text/event-stream` (SSE), la pasa al navegador en cuanto llega cada pedazo.

> **Por qué todo en el mismo dominio** (`filmai.dev/api` y no `api.filmai.dev`): el navegador trata al front y a la API como el **mismo origen**. Las cookies del JWT funcionan sin configuración extra y no hay problemas de CORS. Con dos subdominios también se puede, pero hay más cosas que pueden fallar.

### 6.5 `docker-compose.prod.yml`

Es un archivo **aparte** del de desarrollo: así el desarrollo no cambia en nada. Esqueleto (lo completamos en el PR):

```yaml
services:
  db:
    image: pgvector/pgvector:pg16
    restart: unless-stopped
    env_file: .env.prod
    volumes: [pgdata:/var/lib/postgresql/data]
    # SIN "ports": la base no es alcanzable desde afuera, ni siquiera desde el host.
    healthcheck: { ... igual que en desarrollo ... }

  redis:
    # igual que en desarrollo (con requirepass), con restart y sin ports

  backend:
    build: ./backend
    restart: unless-stopped
    env_file: .env.prod
    command: >
      sh -c "python manage.py collectstatic --noinput &&
             uvicorn filmai.asgi:application --host 0.0.0.0 --port 8000
             --workers 2 --proxy-headers --forwarded-allow-ips='*'"
    volumes: [staticfiles:/app/staticfiles]
    # SIN volumen de código: el código está DENTRO de la imagen.

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile.prod
      args:
        NEXT_PUBLIC_API_URL: https://filmai.dev
        NEXT_PUBLIC_GOOGLE_CLIENT_ID: ${GOOGLE_CLIENT_ID}
    restart: unless-stopped
    environment:
      API_URL_INTERNA: http://backend:8000

  celery-worker:
    build: ./backend
    restart: unless-stopped
    env_file: .env.prod
    environment: { RUN_MIGRATIONS: "false" }
    # sin watchmedo: en producción el código no cambia en caliente
    command: celery -A filmai worker -l info --concurrency=2 --max-memory-per-child=300000

  celery-beat:
    # igual, con: celery -A filmai beat -l info --schedule=/tmp/celerybeat-schedule

  ollama:
    image: ollama/ollama:0.40.14
    restart: unless-stopped
    volumes: [ollamadata:/root/.ollama]

  caddy:
    image: caddy:2
    restart: unless-stopped
    ports: ["80:80", "443:443", "443:443/udp"]   # el ÚNICO servicio con puertos
    env_file: .env.prod
    volumes:
      - ./deploy/Caddyfile:/etc/caddy/Caddyfile:ro
      - staticfiles:/srv/static:ro
      - caddy_data:/data        # ¡acá guarda los certificados! No borrar.
      - caddy_config:/config

volumes: { pgdata, redisdata, ollamadata, staticfiles, caddy_data, caddy_config }
```

Puntos que vale la pena entender:

- **`restart: unless-stopped`:** si el contenedor se cae, o el servidor se reinicia, Docker lo levanta solo. Si lo frenaste vos a mano con `docker compose stop`, respeta esa decisión.
- **Sin `ports` salvo en Caddy:** los contenedores se ven entre sí por la red interna de Docker usando el nombre del servicio (`backend`, `db`…). Desde internet solo se llega al 80 y al 443.
- **Los techos de memoria (`mem_limit`)** se mantienen, con valores más holgados: el frontend ahora necesita unos 512 MB en lugar de 2 GB.
- **`caddy_data`:** si borrás ese volumen, Caddy pide certificados nuevos cada vez que arranca, y Let's Encrypt limita cuántos te da por semana (5 iguales por semana). No lo toques.
- **La UDP en 443** es para HTTP/3, que Caddy activa solo.

### 6.6 `.env.prod.example`

Un ejemplo **versionado**, con las claves vacías, que documenta qué hace falta. El `.env.prod` real vive **solo en el servidor**. ⚠️ **Hoy el `.gitignore` no lo cubre** (ignora `.env`, `.env.local` y `.env.*.local`, pero no `.env.prod`): en este PR hay que agregarlo, para que un `git add .` no lo suba por error. Diferencias con el de desarrollo:

```bash
DEBUG=False
ALLOWED_HOSTS=filmai.dev,www.filmai.dev,backend   # «backend»: el SSR de Next llama a http://backend:8000
CORS_ALLOWED_ORIGINS=https://filmai.dev
FRONTEND_URL=https://filmai.dev
JWT_AUTH_SECURE=True
NUM_PROXIES=1                                   # Caddy (sin esto, el arranque falla a propósito)
OLLAMA_URL=http://ollama:11434
OLLAMA_KEEP_ALIVE=-1m                           # en un servidor el modelo queda cargado siempre
POSTGRES_DB=filmai_prod
# Secretos NUEVOS (no reutilizar los de desarrollo):
SECRET_KEY=          # python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
POSTGRES_PASSWORD=   # python -c "import secrets; print(secrets.token_urlsafe(32))"
REDIS_PASSWORD=      # ídem
DJANGO_SUPERUSER_PASSWORD=
# Caddy: segunda cerradura del admin
ADMIN_BASIC_USER=
ADMIN_BASIC_HASH=
# Monitoreo (etapa 8)
SENTRY_DSN=
```

> **`NUM_PROXIES=1`:** los límites de pedidos por IP (por ejemplo, la recuperación de contraseña) necesitan la IP real del usuario. Detrás de Caddy, la IP real viene en `X-Forwarded-For`, y `NUM_PROXIES=1` le dice a DRF que hay exactamente un proxy de confianza delante. Con 0, todos los usuarios parecerían la misma IP (la de Caddy) y el primero que llegue al límite bloquearía a todos.

### 6.7 Qué se documenta

Como siempre: la decisión en `docs/decisiones.md` y la fila del cuadro de pendientes en `docs/05`, en el mismo PR. Pasar lint y tests antes de mergear.

✅ **Fin de la etapa 2:** PR mergeado con todo lo de producción, y el desarrollo local sigue igual que antes.

---

## 7. Etapa 3 · Dominio y DNS

**Concepto: registros DNS.** El DNS es una base de datos distribuida que responde «¿qué IP tiene este nombre?». Vos cargás *registros* en el panel del proveedor del dominio:

| Tipo | Para qué | Ejemplo |
|---|---|---|
| **A** | Nombre → IPv4 | `filmai.dev → 5.75.x.x` |
| **AAAA** | Nombre → IPv6 | `filmai.dev → 2a01:…` |
| **CNAME** | Un nombre es alias de otro | `www → filmai.dev` |
| **TXT** | Texto libre. Se usa para verificaciones y para los correos (SPF, DKIM, etapa 6) | `v=spf1 include:…` |

En Name.com → *My Domains* → tu dominio → **Manage DNS Records** (o *DNS Records*). Si hay registros que vienen de fábrica (por ejemplo, de una página de *parking*), borralos. Después cargá:

| Type | Host | Answer | TTL |
|---|---|---|---|
| A | *(vacío)* | `<IP>` | 300 |
| AAAA | *(vacío)* | `<IPv6 de Hetzner>` | 300 |
| CNAME | `www` | `filmai.dev` | 300 |

- **Host vacío** significa «el dominio pelado» (`filmai.dev`). Otros paneles, como el de Namecheap, lo escriben `@`: es lo mismo.
- **TTL** (*time to live*): cuántos segundos pueden recordar la respuesta los otros servidores. Bajo (300 = 5 minutos) mientras configurás, así un error se corrige rápido.
- La IPv6 aparece en Hetzner, en la ficha del servidor, debajo de la IPv4.

Comprobá desde tu PC (puede tardar de minutos a una hora):

```bash
# en tu PC (WSL)
dig +short filmai.dev          # tiene que responder <IP>
dig +short www.filmai.dev
```

> **Hacé esto ANTES del primer despliegue.** Caddy pide el certificado al arrancar, y Let's Encrypt comprueba que `filmai.dev` apunte al servidor. Si el DNS todavía no está, el pedido falla y, después de varios intentos, Let's Encrypt te hace esperar.

---

## 8. Etapa 4 · Primer despliegue

### 8.1 Traer el código

```bash
# en el servidor
cd ~
git clone https://github.com/<org>/FilmAI.git      # el repo es público: no hace falta clave
cd FilmAI
```

### 8.2 Crear el `.env.prod`

```bash
# en el servidor
cp .env.prod.example .env.prod
nano .env.prod                  # completar todo (sección 6.6)
chmod 600 .env.prod             # solo tu usuario lo puede leer
```

Las claves de servicios externos (TMDB, DeepSeek, Google, Resend, Brevo) se pegan desde tu `.env` local. **Nunca** las mandes por chat ni las subas al repo. Las generadas (`SECRET_KEY`, contraseñas de la base y de Redis) se crean **nuevas**.

### 8.3 Levantar

```bash
# en el servidor
docker compose -f docker-compose.prod.yml --profile ollama up -d --build
```

- `--build`: construye las imágenes (el frontend tarda unos minutos la primera vez).
- `-d`: *detached*, queda corriendo en segundo plano.

Para no escribir el `-f` cada vez: `echo 'export COMPOSE_FILE=docker-compose.prod.yml' >> ~/.bashrc`. Desde ahí, `docker compose up -d` usa el de producción.

### 8.4 Verificar, de adentro hacia afuera

```bash
# en el servidor
docker compose ps                          # todos «running» o «healthy»
docker compose logs -f backend             # migraciones y «Uvicorn running on…»
docker compose logs caddy | grep -i certificate   # «certificate obtained successfully»
docker compose exec backend python manage.py check --deploy
```

Y desde tu navegador: `https://filmai.dev`. Tiene que mostrar el candado y la Home.

> **El orden de diagnóstico, si algo no anda:** ¿el contenedor corre? (`ps`) → ¿qué dice su log? (`logs`) → ¿responde por dentro? (`docker compose exec caddy wget -qO- http://backend:8000/api/salud/`) → ¿llega desde afuera? Así sabés en qué capa está el problema en vez de adivinar.

---

## 9. Etapa 5 · Datos: catálogo y modelo de Ollama

### 9.1 El modelo de embeddings

```bash
# en el servidor
docker compose exec ollama ollama pull bge-m3
```

Son unos 1,2 GB. Queda guardado en el volumen `ollamadata`, así que no se baja de nuevo al reiniciar.

### 9.2 El catálogo: dos caminos

**Camino A (recomendado): llevar tu base local.** Tu base local ya tiene el catálogo **con los embeddings calculados**. Generarlos en el servidor, con CPU, lleva horas. Además es la mejor práctica de **restore** antes de la etapa 7.

```bash
# en tu PC (WSL), con el Docker local levantado
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > filmai_local.dump
scp filmai_local.dump filmai:~/
```

```bash
# en el servidor: frenar todo menos la base, restaurar y volver a levantar
docker compose stop backend celery-worker celery-beat frontend
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < ~/filmai_local.dump
docker compose up -d
```

- `pg_dump -Fc`: formato *custom*, comprimido. `pg_restore` lo puede restaurar entero o por partes.
- `--clean --if-exists`: borra lo que haya antes de restaurar (la base del servidor está recién creada).
- `--no-owner`: no intenta asignar dueños de tus usuarios locales de Postgres, que en el servidor no existen.

⚠️ **Esto trae también los usuarios de tu base local**, con sus reseñas y listas. Para la demo puede venir bien (hay datos para mostrar), pero tenelo en cuenta. **Borrá el `.dump` de tu PC y del servidor** cuando termines: tiene correos y hashes de contraseñas.

**Camino B: sembrar desde cero.** `docker compose exec backend python manage.py seed_catalogo` tarda unos 50 minutos para 2.000 producciones, y después Celery calcula los embeddings con Ollama, que en CPU tarda bastante más. Es la opción si querés una base limpia, sin usuarios de prueba.

### 9.3 Probar lo importante

Registro, login, Home con filas, una ficha, la búsqueda y **el chat** (es lo que más puede fallar, porque depende de DeepSeek, Ollama y el SSE pasando por Caddy).

✅ **Fin de la etapa 5: la demo ya está a salvo.** Todo lo que sigue suma, pero si algo se complica, esto ya alcanza para presentar.

---

## 10. Etapa 6 · Servicios externos: Google y correos

### 10.1 Login con Google

En Google Cloud Console → *APIs & Services* → *Credentials* → tu cliente OAuth:

- **Authorized JavaScript origins:** agregá `https://filmai.dev`.
- Si hay **Authorized redirect URIs** con `localhost`, agregá las equivalentes con `https://filmai.dev`.

Google rechaza el login desde cualquier origen que no esté en esa lista. Esa lista es justamente su defensa contra sitios que se hacen pasar por el tuyo.

**La pantalla de consentimiento en «In production».** En *APIs & Services* → *OAuth consent screen*, la app de Google puede estar en **Testing** o en **In production**. En *Testing*, **solo pueden entrar las cuentas cargadas como usuarios de prueba**: cualquier otra persona recibe un error de acceso, y eso en la presentación sería un problema. Pasala a *In production*. Con los permisos básicos que pide FilmAI (`openid`, `email` y `profile`), Google no exige una verificación previa. Probalo con una cuenta que **no** esté en la lista de prueba.

### 10.2 Correos que no caigan en spam (SERIO)

**Concepto: SPF, DKIM y DMARC.** Cualquiera puede mandar un correo que *diga* venir de `noreply@filmai.dev`. Para que Gmail le crea, el dueño del dominio publica en su DNS:

- **SPF** (registro TXT): «estos servidores pueden mandar correo en nombre de `filmai.dev`».
- **DKIM** (TXT con una clave pública): cada correo sale **firmado** con la clave privada del servicio, y Gmail verifica la firma con la pública del DNS. Es la misma idea que las claves SSH.
- **DMARC** (TXT): «si un correo dice ser de `filmai.dev` y no pasa SPF ni DKIM, hacé tal cosa».

Pasos:

1. En **Resend** → *Domains* → *Add domain* → `filmai.dev`. Te muestra 3 o 4 registros. Cargalos en Name.com (*Manage DNS Records*, sección 7) y tocá *Verify*.
2. En `.env.prod`: `DEFAULT_FROM_EMAIL=FilmAI <noreply@filmai.dev>`, y **sacá `RESEND_TEST_RECIPIENT`**. Con dominio verificado, Resend ya puede mandar a cualquier dirección.
3. Para el respaldo de **Brevo**, lo mismo: *Senders, domains* → autenticar el dominio. Revisá también *Authorised IPs* (ya anotado en `docs/decisiones.md`): autorizá la IP del servidor.
4. `docker compose up -d` para que tome el `.env.prod` nuevo, y probá con `docker compose exec backend python manage.py send_test_email`.

Para comprobar el resultado: en Gmail, abrí el correo → ⋮ → *Mostrar original*. Tiene que decir `SPF: PASS` y `DKIM: PASS`.

---

## 11. Etapa 7 · Backups (y probar que sirven) (SERIO)

### 11.1 Los conceptos

- **Regla 3-2-1:** 3 copias de los datos, en 2 medios distintos, 1 fuera del lugar. Acá: la base viva, el `.dump` en el disco del servidor y una copia en Backblaze.
- **Un backup que nunca restauraste no es un backup.** Es una esperanza. Muchos equipos descubren el día del desastre que sus backups estaban vacíos o corruptos. Por eso 11.5 no es opcional.
- **Retención:** cuántos días guardás. Si guardás solo el de anoche y un error borró datos hace 3 días, el backup ya tiene el error adentro.
- **RPO** (*cuántos datos podés perder*): con un backup diario, hasta 24 horas. **RTO** (*cuánto tardás en volver*): lo medís en 11.5.

### 11.2 Destino fuera del servidor: Backblaze B2 + rclone

1. Creá una cuenta en Backblaze → **B2 Cloud Storage** → un *bucket* privado `filmai-backups-<algo>`.
2. *Application Keys* → creá una clave **solo para ese bucket**. Principio de mínimo privilegio: si alguien roba la clave desde el servidor, solo llega a los backups.
3. En el servidor:

```bash
# en el servidor
sudo apt install -y rclone
rclone config        # n (nuevo) → nombre: b2 → tipo: b2 → pegás keyID y applicationKey
```

4. **Cifrado (SERIO de verdad):** en `rclone config` creá otro remoto `b2cifrado` de tipo **crypt** que apunte a `b2:filmai-backups-<algo>`. rclone cifra **antes** de subir: Backblaze guarda bytes ilegibles. Guardá la contraseña del cifrado en tu gestor de contraseñas. **Sin ella, los backups no sirven ni para vos.**

### 11.3 El script

`~/FilmAI/deploy/backup.sh` (lo versionamos en el PR, sin secretos adentro):

```bash
#!/bin/bash
# Backup diario de la base de FilmAI: dump local + copia cifrada a Backblaze.
set -euo pipefail          # cortar ante cualquier error (y no seguir como si nada)

DIR=/var/backups/filmai
FECHA=$(date +%F_%H%M)
cd /home/gonza/FilmAI

# 1. Dump comprimido. Las variables se leen DENTRO del contenedor (comillas simples).
docker compose -f docker-compose.prod.yml exec -T db \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$DIR/filmai_$FECHA.dump"

# 2. Si el dump salió vacío, es un error aunque pg_dump no lo haya dicho.
[ -s "$DIR/filmai_$FECHA.dump" ] || { echo "dump vacío"; exit 1; }

# 3. Retención local: 7 días.
find "$DIR" -name 'filmai_*.dump' -mtime +7 -delete

# 4. Copia fuera del servidor, cifrada.
rclone copy "$DIR" b2cifrado:

# 5. Avisar que terminó bien (sección 12.2). Si este aviso no llega, te alertan.
curl -fsS -m 10 --retry 3 "$HEARTBEAT_BACKUP_URL" > /dev/null
```

```bash
# en el servidor
sudo mkdir -p /var/backups/filmai && sudo chown gonza:gonza /var/backups/filmai
chmod 700 /var/backups/filmai          # los dumps tienen datos personales
chmod +x ~/FilmAI/deploy/backup.sh
```

### 11.4 Programarlo con cron

**Concepto: cron.** Es el programador de tareas de Linux. Cada línea dice *cuándo* (minuto, hora, día del mes, mes, día de la semana) y *qué*.

```bash
# en el servidor
crontab -e
```

```
HEARTBEAT_BACKUP_URL=https://hc-ping.com/<tu-id>
30 2 * * * /home/gonza/FilmAI/deploy/backup.sh >> /var/backups/filmai/backup.log 2>&1
```

`30 2 * * *` = todos los días a las 2:30. Es **antes** de la sync de las 3:00 a propósito: si la sync rompiera algo, tenés el estado de justo antes.

Probalo a mano una vez (`~/FilmAI/deploy/backup.sh`) y comprobá que el archivo aparezca en `/var/backups/filmai` y en Backblaze.

### 11.5 Simulacro de restore (la parte importante)

Restauramos el backup **en una base aparte**, sin tocar la real, y comprobamos que tenga datos:

```bash
# en el servidor
rclone copy b2cifrado:filmai_<fecha>.dump /tmp/restore/       # lo bajamos DE AFUERA, como en un desastre real
docker run -d --name prueba-restore -e POSTGRES_PASSWORD=prueba pgvector/pgvector:pg16
sleep 5
docker cp /tmp/restore/filmai_<fecha>.dump prueba-restore:/tmp/b.dump
docker exec prueba-restore createdb -U postgres prueba
time docker exec prueba-restore pg_restore -U postgres -d prueba --no-owner /tmp/b.dump
docker exec prueba-restore psql -U postgres -d prueba -c '\dt'          # ¿están las tablas?
docker exec prueba-restore psql -U postgres -d prueba -c 'select count(*) from <tabla de producciones>'
docker rm -f prueba-restore && rm -rf /tmp/restore
```

- El `time` te da el **RTO** real: cuánto tardás en volver.
- Bajarlo **desde Backblaze** comprueba toda la cadena: subida, cifrado, descifrado y el dump en sí.

Anotá el resultado (fecha, tamaño, cantidad de filas, tiempo). Es el tipo de evidencia que se muestra en una presentación.

---

## 12. Etapa 8 · Monitoreo (SERIO)

### 12.1 Errores: Sentry

**Concepto:** cuando el backend tira una excepción en producción, nadie la ve: `DEBUG=False` muestra un 500 genérico. Sentry captura la excepción con su traceback y el contexto, la agrupa con las iguales y te avisa por correo.

1. Activá Sentry desde el Student Pack y creá un proyecto **Django**. Copiá el **DSN**: es la dirección a la que el SDK manda los errores.
2. Se agrega `sentry-sdk[django,celery]` a `requirements.txt`, y en `settings.py`:

```python
SENTRY_DSN = config("SENTRY_DSN", default="")
if SENTRY_DSN:                       # en desarrollo y en CI queda apagado
    import sentry_sdk
    from sentry_sdk.integrations.celery import CeleryIntegration

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[CeleryIntegration(monitor_beat_tasks=True)],
        send_default_pii=False,      # no mandar correos, IPs ni cookies de usuarios
        traces_sample_rate=0.1,
        environment="produccion",
    )
```

- `send_default_pii=False`: Sentry es un servicio externo y no tiene por qué recibir datos personales de los usuarios. Es lo que pedía `docs/05`.
- `monitor_beat_tasks=True`: **esto resuelve el pendiente del aviso de la sync diaria.** Cada tarea programada de Beat le avisa a Sentry *Crons* cuando arranca y cuando termina. Si falla, o **si no corre a la hora esperada**, Sentry te avisa. Es la diferencia entre «falló» y «no pasó», que `docs/05` dice que hoy nadie detecta.

Para probar: forzá un error (por ejemplo, una vista temporal que haga `1/0`) y miralo llegar a Sentry.

### 12.2 Que los backups corrieron: heartbeat

**Concepto: heartbeat** (latido). Al revés del monitoreo normal: en vez de avisarte cuando algo *falla*, te avisa cuando algo **no avisó** que terminó bien. Sirve para lo que puede fallar en silencio, como un cron que no se ejecutó.

En healthchecks.io (plan gratis): creá un *check* «backup FilmAI», período 1 día, gracia 1 hora. La URL que te da va en `HEARTBEAT_BACKUP_URL` (11.4). Si a las 3:30 no llegó el ping, te manda un correo.

### 12.3 Que el sitio está arriba: UptimeRobot

En UptimeRobot (gratis): dos monitores HTTP(S), cada 5 minutos:

- `https://filmai.dev`: el frontend.
- `https://filmai.dev/api/salud/`: el backend, la base y Redis (6.3).

Mira desde varios países. Si falla, te avisa por correo, y te avisa de nuevo cuando vuelve. Con eso tenés el **historial de disponibilidad**, que también es un buen dato para la presentación.

### 12.4 Recursos del servidor

Sin instalar nada, para mirar a mano:

```bash
docker stats --no-stream        # CPU y RAM de cada contenedor
free -h                         # memoria del servidor
df -h /                         # disco
```

Hetzner muestra además gráficos de CPU, disco y red en la pestaña *Graphs* del servidor.

---

## 13. Cómo actualizar la app ya desplegada

Cuando se mergea algo a `main`:

```bash
# en el servidor
cd ~/FilmAI
git pull
docker compose up -d --build       # reconstruye solo lo que cambió
docker compose ps                  # comprobar que todo volvió
```

Las migraciones se aplican solas: el `entrypoint.sh` corre `migrate` cada vez que arranca el backend.

> **Antes de un `git pull` que trae migraciones, corré un backup a mano** (`~/FilmAI/deploy/backup.sh`). Una migración que sale mal es el caso más común en que se usa un backup.

**Extra si sobra tiempo: despliegue continuo (CD).** Un workflow de GitHub Actions que, al mergear a `main` con el CI en verde, entra por SSH al servidor y corre esos mismos comandos. Se usa una clave SSH **aparte**, solo para el deploy, guardada como *secret* del repo. Es el paso natural después del CI que ya tienen.

---

## 14. Checklist antes de presentar

**De punta a punta, en el dominio real:**

- [ ] `https://filmai.dev` abre con candado, y `http://` redirige a `https://`.
- [ ] `www.filmai.dev` redirige a `filmai.dev`.
- [ ] Registro con un Gmail que no sea del equipo: el correo de confirmación llega a la bandeja de entrada (no a spam) y **se ve el logo**, que se carga desde `FRONTEND_URL`.
- [ ] Login, logout y **recuperar la contraseña** de punta a punta.
- [ ] Login con Google con una cuenta que **no** sea usuario de prueba (10.1).
- [ ] Home, ficha, búsqueda normal y **búsqueda semántica**, «More like…» (Ollama), reseñas, listas, Favoritos, Viendo, Settings y cambio de idioma.
- [ ] **El chat responde y se ve el texto aparecer de a poco** (SSE a través de Caddy). Hay saldo cargado en DeepSeek.
- [ ] `/admin/` con estilos (si está la cerradura de Caddy, pide primero esa contraseña).

**El servidor:**

- [ ] `check --deploy` sin advertencias importantes.
- [ ] **Reinicio:** `sudo reboot` y, a los dos minutos, todo arriba solo, sin tocar nada (`restart: unless-stopped`).
- [ ] **Puertos cerrados desde afuera:** desde tu PC, `nmap -Pn -p 22,80,443,3000,5432,6379,8000,11434 filmai.dev`. Solo 22, 80 y 443 tienen que aparecer `open`; el resto, `filtered` o `closed`.
- [ ] **Tareas nocturnas:** correr a mano la sync y el backfill de embeddings (`docker compose exec backend python manage.py shell` y llamar las tareas con `.delay()`) y mirar los logs del worker. A la mañana siguiente, revisar en los logs de `celery-beat` y `celery-worker` que corrieron solas entre las 3 y las 5.
- [ ] Hay un backup de anoche, y el simulacro de restore está anotado (11.5).
- [ ] Si se hicieron: Sentry recibió el error de prueba y UptimeRobot está en verde.

**La presentación:**

- [ ] Probado desde el celular con datos móviles (otra red, otro dispositivo).
- [ ] **Plan B:** el entorno local levantado en tu notebook, por si falla internet en la presentación.

---

## 15. Después de presentar: bajar todo

En este orden:

1. **Último backup** y bajalo a tu PC, por si algún día querés volver a levantarlo: `scp filmai:/var/backups/filmai/<último>.dump .`
2. **Hetzner:** borrá el servidor (*Delete*, no *Power off*). Borrá también el firewall y la clave SSH del proyecto, o el proyecto entero. Comprobá en *Billing* que no quede nada cobrando.
3. **Backblaze:** borrá el bucket (o dejalo, entra en la capa gratis).
4. **Google Cloud:** sacá `https://filmai.dev` de los orígenes autorizados.
5. **Resend y Brevo:** quitá el dominio.
6. **Sentry, UptimeRobot y healthchecks.io:** pausá o borrá los monitores, o te van a llegar correos de «sitio caído».
7. **Claves:** las de TMDB, DeepSeek, Resend y Brevo estuvieron en un servidor de internet. Lo prolijo es **rotarlas** (generar nuevas y revocar las viejas). Es poco trabajo y es lo que se hace en un despliegue real.
8. **El dominio:** comprobá en Name.com que la renovación automática siga desactivada (4.2). Así vence solo al año y no te cobran nada.
9. En tu PC, borrá el `filmai_local.dump` de la etapa 5.

---

## 16. Si algo falla

| Síntoma | Causa probable | Qué mirar |
|---|---|---|
| `ssh` responde `Permission denied (publickey)` | Clave equivocada o permisos de `.ssh` | `ssh -v filmai` (modo detallado); permisos 700/600 (5.4) |
| El navegador dice que el sitio no es seguro, o el certificado falla | El DNS no apuntaba al servidor cuando Caddy pidió el certificado | `dig +short filmai.dev`; `docker compose logs caddy` |
| `502 Bad Gateway` | Caddy no llega al contenedor (caído o arrancando) | `docker compose ps`; logs del backend o del frontend |
| `400 Bad Request` en todo el backend | Falta el dominio en `ALLOWED_HOSTS` | `.env.prod`, después `docker compose up -d` |
| `CSRF verification failed` al hacer POST | `CORS_ALLOWED_ORIGINS` sin `https://`, o falta `SECURE_PROXY_SSL_HEADER` | 6.3 y 6.6 |
| El front llama a `localhost:8000` | La imagen se compiló sin el `NEXT_PUBLIC_API_URL` correcto | 6.1: **reconstruir** con `--build`; reiniciar no alcanza |
| El admin sin estilos | No corrió `collectstatic`, o falta el volumen compartido con Caddy | 6.2 y 6.5 |
| El chat llega todo junto al final | Algo retiene el streaming | Logs de Caddy; la cabecera `Content-Type: text/event-stream` |
| El backend no arranca: «Definí NUM_PROXIES» | Falta en `.env.prod` | Es a propósito (6.6) |
| Contenedor `Exited (137)` | Se pasó de su `mem_limit` | `docker stats`; subir el techo de ese servicio |
| La búsqueda semántica no devuelve nada | Falta el modelo, o `OLLAMA_URL` mal | `docker compose exec ollama ollama list` (9.1) |
| Me quedé afuera del SSH | Configuración de 5.5 con un error | Hetzner → servidor → **Console** (consola web, entra como si tuvieras el teclado conectado) |

---

## 17. Glosario

- **VPS / VM:** una computadora virtual dentro de un servidor físico de otro. Tenés root y la manejás como propia.
- **SSH:** protocolo para abrir una terminal remota, cifrada.
- **Proxy inverso:** un servidor que recibe los pedidos de internet y los reenvía a los servicios internos. El navegador solo habla con él.
- **TLS / HTTPS:** cifrado entre el navegador y el servidor. El **certificado** prueba que el servidor es de verdad `filmai.dev`.
- **Let's Encrypt:** una autoridad que da certificados gratis, automáticamente, si probás que controlás el dominio.
- **DNS:** el sistema que traduce nombres a IPs.
- **TTL:** cuánto tiempo se puede recordar una respuesta del DNS.
- **ASGI / WSGI:** las dos formas en que un servidor de Python le pasa pedidos a Django. ASGI permite respuestas que se transmiten de a poco (SSE del chat). WSGI no.
- **uvicorn:** un servidor ASGI de producción.
- **Imagen / contenedor:** la imagen es la plantilla (código y dependencias). El contenedor es una imagen corriendo.
- **Volumen:** disco de Docker que sobrevive cuando se borra un contenedor. Ahí viven la base, los certificados y el modelo de Ollama.
- **Hardening:** reducir lo que un atacante puede tocar: menos puertos, menos permisos, menos servicios.
- **Defensa en profundidad:** varias capas de seguridad independientes, para que un error en una no alcance.
- **Mínimo privilegio:** cada usuario o clave tiene solo los permisos que necesita.
- **RPO / RTO:** cuántos datos podés perder (RPO) y cuánto tardás en volver (RTO).
- **Heartbeat:** una señal periódica de «sigo vivo». Su *ausencia* dispara la alerta.
- **HSTS:** una cabecera que le dice al navegador que use solo HTTPS con ese sitio durante un tiempo.
- **SPF / DKIM / DMARC:** registros DNS que prueban que un correo salió de verdad de tu dominio.
