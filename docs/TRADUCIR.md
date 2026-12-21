# Traducir BlockHost

BlockHost está escrito en español. Cada idioma son tres archivos en `app/web/idiomas/` (`xx` es el código del idioma, como `pt`):

| Archivo | Qué trae |
|---|---|
| `xx.js` | Lo que se ve en la pantalla |
| `xx-servidor.js` | Los mensajes que manda el programa |
| `xx-fuera.json` | Avisos de Discord y Windows, instalar y desinstalar |

## Agregar un idioma

1. Copia los tres archivos de `en` con el código nuevo. En los `.js`, cambia `IDIOMAS.agregar("en", ...)` por tu código.
2. Traduce solo lo de la derecha. Lo de la izquierda es el texto en español y no se toca. En el `.json`, traduce los valores.
3. Agrega una línea a `LISTA`, al principio de `app/web/idiomas.js`, con el nombre en su propio idioma: `fr: "Français",`.

Nada más: el selector, el idioma de la PC y las pruebas salen de esa lista.

## Reglas con números y nombres

Lo que cambia va entre barras, con un hueco por cada dato:

```js
[/^Quitar a (.+)$/, "Remove $1"],
[/^Hace (\d+) minutos$/, "$1 minutes ago"],
```

- `$1` pone el dato tal cual: un número, un nombre.
- `$t1` lo pone traducido: úsalo si el dato es otro texto de BlockHost.
- Puedes cambiar el orden de los huecos, no quitarlos.
- La primera regla que coincide gana. Deja el orden que ya traen.
- En el `.json` los huecos son `{}` y `{lista}`: también se quedan.

## Cómo suena

Igual que en español (ver [TEXTOS.md](TEXTOS.md)): como un amigo que sabe. Frases cortas, sin tecnicismos, sin emojis.

- No traduzcas palabra por palabra: di lo que diría alguien de ahí.
- Usa las palabras del Minecraft de ese idioma: "lista branca", "Sobrevivência".
- Elige una palabra para cada cosa y no la cambies.
- Que no sea mucho más largo que el español: los botones son chicos.
- No se traducen comandos, nombres de archivos ni nombres propios (Fabric, Modrinth, Paper).
- Cuidado si tu traducción es igual a otro texto en español con otro sentido. "Apagar" en portugués es borrar: por eso ahí se usa "Excluir" y "Desligar".

Palabras del portugués de Brasil:

| Español | Portugués |
|---|---|
| prender / apagar | ligar / desligar |
| respaldo | backup |
| borrar / quitar | excluir / remover |
| contraseña | senha |
| puerto | porta |
| semilla | semente |
| No se pudo... Prueba otra vez. | Não foi possível... Tente de novo. |

## Revisar

Hace falta [Node](https://nodejs.org).

```
cd app
python pruebas/extraer_textos.py               lo que falta de la pantalla
python pruebas/extraer_mensajes.py --faltan    lo que falta del programa
python -m unittest pruebas.prueba_idiomas pruebas.prueba_mensajes
python -m unittest pruebas.prueba_interfaz.PruebaMasIdiomas
```

La última abre todas las pantallas en los idiomas nuevos y avisa si algo se sale. Las fotos quedan en `capturas/`: míralas.

Para que las pruebas noten mejor un pedazo en español, agrega a `_ESPANOL_EN` (en `pruebas/extraer_textos.py`) palabras del español que no existan en tu idioma. Es opcional.

## El instalador de Windows

También es opcional: sin esto, el instalador sale en inglés y BlockHost en el idioma de la PC. En `build/instalador.iss` agrega la línea de tu idioma en `[Languages]` y sus dos textos (`ConfirmUninstall` y `Soltar`). Sirve si Inno Setup ya trae ese idioma.
