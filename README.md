# BlockDeck

Programa en español para crear y manejar un servidor de Minecraft en tu casa, sin saber de comandos.

- **En esta computadora (Windows):** crea el servidor en un par de clics (Vanilla, Paper, Purpur, Fabric, Quilt, Forge o NeoForge). BlockDeck descarga Java solo.
- **En otra computadora con Linux:** se conecta por SSH. Sirve, por ejemplo, para una mini PC que hace de servidor.

Antes se llamaba BlockHost. Si ya lo usabas, tus servidores, ajustes, respaldos y temas siguen igual: BlockDeck lee la misma carpeta de antes.

## Qué puedes hacer

- Prender, apagar y reiniciar el servidor, y ver quién está jugando
- Jugadores: lista blanca, operadores, expulsar o banear, modo de juego
- Ayudantes: da acceso a otras personas, desde tu casa o desde otra (con Tailscale), elige qué puede hacer cada una y mira quién hizo qué
- Contenido: buscar e instalar mods y texturas de Modrinth. Si el servidor no arranca, el cambio se deshace solo
- Mundos: crear, traer, cambiar, copiar y ajustar las reglas del juego. Guarda cualquiera en un .zip para compartirlo, y recupera uno borrado hasta 7 días después
- Respaldos diarios del mundo, en varios lugares a la vez (USB, otro disco, disco de red, la carpeta de Google Drive, OneDrive o Dropbox, Nextcloud, SFTP o S3), y restaurar con un clic. Antes de cambiar de versión o de tipo de servidor siempre se hace una copia
- "¿Qué pasó?": explica en español por qué se cayó el servidor y ofrece un botón para arreglarlo
- Vigilante: si el servidor se cae, lo vuelve a prender, con un freno para no quedar en bucle
- Windows: prender el servidor al iniciar la PC, evitar que la PC se duerma mientras hay jugadores y abrir el puerto en el Firewall
- Windows: al cerrar la ventana puede seguir junto al reloj, gastando menos memoria. Desde su icono ves cuántos juegan y prendes o apagas el servidor
- A tu gusto: elige qué sale en el menú, en Inicio, abajo y arriba; colores, fondo (también una imagen tuya) y letra. Se guarda en un archivo para llevarlo a otra PC
- Se actualiza solo cuando sale una versión nueva. Tu versión se ve siempre en el menú, y en Ajustes > Acerca de BlockDeck puedes buscar otra y leer qué trae

## Guía para empezar

¿Nunca has hecho un servidor? La [guía](docs/guia/index.html) va paso a paso y con imágenes: instalar, crear, invitar amigos, mods, respaldos y qué hacer si algo falla. También está [en inglés](docs/guia/en/index.html). Por ahora se lee bajando el código y abriendo `docs/guia/index.html` en tu navegador.

## Descargar

Ve a **[Releases](https://github.com/wL-web1/BlockHost/releases/latest)** y baja `BlockDeck-instalar.exe`. Ábrelo y listo: BlockDeck queda en el menú de Inicio. No pide permiso de administrador.

Windows puede mostrar el aviso "Windows protegió su PC" porque el programa todavía no está firmado. Toca **Más información → Ejecutar de todas formas**.

Si ya usabas la carpeta del zip, instala encima sin miedo: tus servidores y mundos no se tocan. Después puedes borrar esa carpeta.

¿Quieres una versión anterior? Están todas en [Releases](https://github.com/wL-web1/BlockHost/releases), cada una con lo que trajo.

¿Prefieres no instalar nada? Baja `BlockDeck-windows.zip`, descomprímelo donde quieras y abre `BlockDeck\app\BlockDeck.exe`.

### Linux

Baja `BlockDeck-linux-x86_64.tar.gz` (PC normal) o `BlockDeck-linux-arm64.tar.gz` (Raspberry Pi y similares), descomprímelo y corre `./BlockDeck/instalar.sh`. BlockDeck queda en tu menú de aplicaciones, sin usar sudo. Si la ventana no abre, se abre en el navegador.

Sin pantalla, un solo comando (cambia `x86_64` por `arm64` si hace falta):

```
wget -qO- https://github.com/wL-web1/BlockHost/releases/latest/download/BlockDeck-linux-x86_64.tar.gz | tar xz && ./BlockDeck/app/BlockDeck --servidor
```

### Desinstalar

En Windows, desde **Configuración → Aplicaciones**. En Linux, con **Desinstalar BlockDeck** en el menú, o con `~/.local/share/BlockDeck/desinstalar.sh`.

BlockDeck apaga el servidor guardando el mundo y pregunta si conservas tus mundos y respaldos. Si dices que sí, se quedan donde están, y al instalar otra vez siguen ahí.

## Privacidad y seguridad

- La app solo escucha en tu propia computadora (127.0.0.1) y cada sesión usa un código aleatorio.
- La contraseña de Linux vive solo en memoria y nunca se guarda en el disco.
- La llave SSH del servidor se comprueba. Si cambia, BlockDeck no se conecta.
- Las actualizaciones se bajan de este repositorio y se comprueba su huella (sha256) antes de instalarlas.

## Compilar desde el código

```
pip install pyinstaller paramiko psutil pywebview spake2 cryptography
python build/empaquetar.py
```

El resultado queda en `build/salida/`. Para el instalador de Windows hace falta Inno Setup 6: `python build/empaquetar.py --instalador`. Para probar sin compilar: `python app/servidor.py`. Para revisar todo (linter y pruebas): `python build/revisar.py`.

Cada noche GitHub crea servidores de Minecraft de verdad (Vanilla, Paper y Fabric, en Windows y Linux), los respalda, los restaura y los apaga. Una versión nueva solo se publica después de 7 noches seguidas sin fallos. Para correrlo a mano: `python build/probar_minecraft.py --tipo paper --acepto-la-eula`. Lee antes la [licencia de Minecraft](https://aka.ms/MinecraftEULA).

## Estructura

| Carpeta | Qué hay |
|---|---|
| `app/servidor.py` | La app: el servidor web local y el arranque. Cada tema tiene su archivo al lado (`sesiones.py`, `cambios.py`, `acciones.py`...) |
| `app/web/` | La interfaz (HTML, CSS y JS, sin librerías); cada pantalla en `js/` |
| `minipc/` | Scripts que corren donde está el servidor: estado, respaldos, instalador, mods y mundos, vigilante de Windows |
| `build/` | Archivos para compilar el `.exe` y armar la descarga |
| `docs/guia/` | La guía. Sus imágenes salen de la app con datos inventados: `python build/capturas.py` las hace otra vez |

## Licencia

[GPL-3.0](LICENSE). Puedes usarlo, cambiarlo y compartirlo, pero si publicas una versión modificada también tiene que ser libre y con su código.

BlockDeck no es un producto oficial de Minecraft. No está aprobado ni asociado con Mojang ni Microsoft.
