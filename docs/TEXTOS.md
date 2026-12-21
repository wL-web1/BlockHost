# Como escribe BlockHost (glosario)

Voz: como un amigo que sabe, no como un manual. Tutea. Frases cortas (maximo 120 letras), una idea por frase.
Di que pasa y que hacer. Sin relleno ("Por favor", "simplemente", "facilmente", "de forma", "correctamente", "exitosamente").
Sin punto final en botones, titulos ni etiquetas; con punto en frases completas. Tildes y ¿ ¡ siempre. Mayuscula solo al empezar. Sin emojis.

| Se dice | No se dice |
|---|---|
| prender / apagar / reiniciar (el servidor, la PC); prendido, apagado | iniciar, encender, detener, parar, arrancar, levantar |
| PC ("la PC del servidor", "esta PC") | computadora, equipo, ordenador, maquina, dispositivo |
| respaldo / respaldar / restaurar | copia de seguridad, backup (una "copia" es solo un archivo copiado a otra carpeta) |
| lista blanca | whitelist, lista de permitidos |
| servidor (el de Minecraft) | server, servicio, instancia |
| mundo, mod, plugin, modpack, jugador | save, complemento, usuario (para un jugador) |
| entrar / salir (jugadores), dejar entrar | conectarse, desconectarse, login, loguear |
| "dirección para entrar" | IP publica, host, hostname (en la pantalla principal) |
| permisos de administrador del juego: "operador" | op, admin, OP |
| va lento / va bien | lag, TPS, tick, ms por tick (solo en modo experto y en Rendimiento) |
| (nada: se ve solo en modo experto) | chunk, spawn, loader, RCON, SSH, DHCP, UPnP, CPU, swap, Kernel, script, log, API |
| contraseña, código | password, clave, token |
| PIN (solo el bloqueo de esta PC) | |
| "abrir el puerto" solo donde se hace; explicado una vez | port forwarding, NAT, firewall sin explicar (Firewall de Windows si es su nombre) |
| Guardar, Cancelar, Cerrar, Volver, Entendido | Aceptar, OK, Ok, Continuar, Sí continuar, Hecho (como boton) |
| "No se pudo ..." + que hacer | Error, Fallo, Excepcion, Operacion fallida |

Hay modo simple y modo experto (Ajustes, arriba). En simple no sale ninguna palabra tecnica: la lista esta en `TECNICAS_SIMPLE` de `prueba_textos.py`,
y `prueba_interfaz.py` la busca en cada pantalla. "IP" y "RAM" si se dicen: quien juega Minecraft las conoce.

Cada tarjeta lleva un titulo, una linea de ayuda si hace falta, el contenido y los botones abajo a la derecha. En una pantalla no hay dos titulos
que digan lo mismo, y un subtitulo dice algo que su titulo no dijo: lo revisa `problemas()` (`falso/navegador.py`) en cada pantalla.

Los comandos de Minecraft, los nombres de archivos, los nombres propios (Fabric Loader, Modrinth, Paper) y lo que devuelve Minecraft no se traducen ni se corrigen.
