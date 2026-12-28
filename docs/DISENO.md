# Sistema de diseno de BlockDeck: "Panel de pizarra"

Este documento dice como se ve BlockDeck y por que. Todo vive como variables CSS
en `app/web/app.css` (`:root` = tema claro, `body.oscuro` = tema oscuro). Regla de oro:
**en el CSS no se escriben colores, tamanos, radios ni duraciones sueltos; siempre un token.**

## La idea

- **Pizarra**: fondo casi negro (o gris muy claro), con un toque azul frio como la pizarra profunda de Minecraft. Plano: sin degradados,
  vidrio, brillo ni sombras en reposo. Las superficies se separan por un paso de color y una linea.
- **Celeste**: el acento es un azul celeste (elegido por el usuario). Marca lo activo, lo principal y el foco del teclado.
- **Lo que se toca lleva borde**: todo boton, campo o tarjeta que se pueda tocar tiene un borde de 3:1 o mas (`--borde-capa`).
- **El logo es la identidad; la luz, el estado**: el logo oficial de BlockDeck va siempre en la cabecera. En Inicio sale una vez la foto del
  servidor (`.foto-srv`) con una luz suave del color del estado (`data-luz`); apagado o sin conexion, la foto queda en gris y sin luz. Quien
  prefiera el bloque de mineral (`js/mineral.js`) lo elige en Personalizar (`dibujo`). En grande va el nombre del servidor y su estado, chico, debajo; o al reves (`enGrande`). Los dos dicen solo la conexion con el servidor: esmeralda (prendido), oro (prendiendo o con
  tirones), amatista (durmiendo), redstone roto (se cayo), piedra sola (apagado) y un contorno vacio (sin conexion). No usarlo de adorno.
- **Inicio en una sola vista** (`prueba_una_vista`): el estado y su boton gigante (`.btn-gigante`, solo ahi); debajo la direccion para
  copiar con si tus amigos ya pueden entrar, tres datos (Jugadores, Memoria, Rendimiento) y dos botones (Respaldar ahora, Consola). La franja de
  abajo viene vacia y solo sale con un aviso. "Tus amigos ya pueden entrar" (`js/entran.js`) se dice solo si una prueba contesto. A 1280x800 no hay que bajar, salvo con letra grande o con un aviso. Si se cayo, la causa va primero.
- **Cifras, direcciones y consola** en JetBrains Mono.
- **El estilo de antes sigue** como el tema "Cielo y pasto" en Ajustes > Personalizar > Temas: `data-estilo="cielo"` en `<body>` le devuelve sus
  colores, el cielo, el vidrio, el pasto de Inicio y el brillo. Las tablas de este documento son las del estilo nuevo; `prueba_css` mide los dos.
- Donde todavia no hay nada va un dibujo propio de pixeles (`js/dibujos.js`, rejilla de 32 x 18), que falta y un solo
  boton para empezar. Uno distinto por tema (fogata, cofre, letrero...), nunca un icono generico. Lo cuida `prueba_vacias.py`.
- Teclado y lector de pantalla (`js/lector.js`): lo que esta mal en un campo va escrito junto a el con `errorCampo()`, no en un
  aviso; en una ventana, con `revisar` del boton, asi no se cierra ni se pierde lo escrito. Lo que cambia solo se dice una vez con
  `decir()`. `prueba_teclado` hace las 8 tareas de siempre sin raton y `prueba_accesible` revisa cada pantalla.
- La primera vez sale un recorrido (`js/recorrido.js`): oscurece todo menos el boton que explica. Se salta, se repite en
  Ajustes y brinca lo que esa persona no ve. Si cambias de lugar un boton del menu o de Inicio, revisa `PARADAS`.
- Crear un servidor empieza por que quieres jugar (`PARA_JUGAR` en `js/crear.js`), con la version ya elegida: cuatro clics
  desde "En esta PC". Paper, Fabric y demas quedan en "Cambiar la version". La licencia (EULA) nunca viene marcada.
- La barra de arriba (`js/barra.js`) siempre tiene fondo y una linea fina (`--linea-barra`). En "Cielo y pasto" es de vidrio y al
  bajar se marca mas. En Inicio, el estado y Prender o Apagar los dice la tarjeta del servidor; suben a la barra cuando ya no se ve.
- Un detalle propio: la marca de la seccion activa en la barra izquierda es un bloque solido de 4px,
  y el separador de datos del servidor es un cuadradito (un "pixel"), no un punto.

## Paleta

### Neutros y texto

| Token | Oscuro | Claro | Uso |
|---|---|---|---|
| `--fondo` | `#0b0d10` | `#f6f7f8` | fondo de la ventana |
| `--riel` | `#12161b` | `#ffffff` | barra de iconos izquierda |
| `--sup` | `#12161b` | `#ffffff` | superficie 1: tarjetas, modales |
| `--sup2` | `#1a1f26` | `#eff1f4` | superficie 2: cosas dentro de una tarjeta, campos |
| `--sup3` | `#262d36` | `#e3e7ec` | superficie 3: hover, pistas de barras |
| `--sup-alta` | `#303944` | `#f8f9fb` | hover de un control que ya esta en superficie 3 |
| `--borde` | `#262d36` | `#d3d8de` | bordes de tarjetas y separadores |
| `--borde-fuerte` | `#6c7885` | `#7f8a96` | borde en hover |
| `--texto` | `#f2f4f7` | `#0e1216` | texto principal |
| `--suave` | `#a3adb9` | `#4c5661` | texto secundario, etiquetas |
| `--tenue` | `#8f9aa7` | `#5a646f` | texto terciario, placeholder, hora |
| `--deshabilitado` | `#5d6878` | `#9aa4b1` | solo decoracion (separadores), nunca texto que haya que leer |

### Acento celeste

| Token | Oscuro | Claro | Uso |
|---|---|---|---|
| `--acento` | `#4cb4f5` | `#076bab` | boton principal, activo, enlaces, foco |
| `--acento-hover` | `#72c5f8` | `#065d95` | boton principal con el raton encima |
| `--acento-presionado` | `#2f9fe4` | `#054f80` | boton principal presionado |
| `--acento-tenue` | `rgba(76, 180, 245, .14)` | `#e0f0fb` | fondo de lo seleccionado, pills, icono de categoria |
| `--acento-linea` | `rgba(76, 180, 245, .40)` | `rgba(7, 107, 171, .34)` | anillo de foco de campos, seleccion de texto |
| `--sobre-acento` | `#05192a` | `#ffffff` | texto encima del acento |
| `--pasto` | `#4cb4f5` | `#076bab` | solo el boton Prender (`--pasto-hover` al pasar el raton) |
| `--sobre-pasto` | `#05192a` | `#ffffff` | texto encima del pasto |

En claro el celeste se oscurece (`#076bab`) porque un celeste brillante sobre blanco no se lee
(no pasa 4.5:1). En oscuro es brillante y el texto encima es casi negro azulado.

### Estados (minerales)

| Token | Oscuro | Claro | Fondo tenue oscuro | Fondo tenue claro |
|---|---|---|---|---|
| `--ok` (esmeralda) | `#4cc98f` | `#12774a` | `rgba(76, 201, 143, .14)` | `#e1f3e9` |
| `--aviso` (oro) | `#f0b44c` | `#8d5400` | `rgba(240, 180, 76, .14)` | `#fcf0d9` |
| `--peligro` (redstone) | `#f57f7f` | `#b9262d` | `rgba(245, 127, 127, .14)` | `#fce8e8` |
| `--info` | `#4cb4f5` | `#076bab` | `rgba(76, 180, 245, .14)` | `#e0f0fb` |
| `--dormido` (amatista) | `#b39cf7` | `#6c4bd0` | `rgba(179, 156, 247, .14)` | `#eeeafd` |
| `--gris-tenue` | | | `rgba(155,168,183,.12)` | `#e9edf2` |

`--info` es siempre celeste, aunque la persona elija otro acento: en naranja o verde pareceria una advertencia.

Los fondos tenues (`--ok-tenue`, `--aviso-tenue`, etc.) son para pills y alertas. En claro son
tintes solidos porque las transparencias de colores oscuros se veian sucias sobre el gris claro.
Para un boton de peligro relleno (confirmar en un modal) el texto usa `--sobre-peligro`
(`#1c0a0b` en oscuro, `#ffffff` en claro).

### Contraste (WCAG AA)

Calculado con el script de Python del final de este documento (formula de luminancia relativa de WCAG 2.1).
Texto normal necesita 4.5:1; iconos y texto grande, 3:1. Todo pasa.

#### Tema oscuro

| Par | Ratio | Minimo |
|---|---|---|
| texto #f2f4f7 sobre fondo #0b0d10 | 17.66 | 4.5 |
| texto #f2f4f7 sobre sup #12161b | 16.48 | 4.5 |
| texto #f2f4f7 sobre sup2 #1a1f26 | 15.03 | 4.5 |
| suave #a3adb9 sobre fondo #0b0d10 | 8.56 | 4.5 |
| suave #a3adb9 sobre sup #12161b | 7.99 | 4.5 |
| suave #a3adb9 sobre sup2 #1a1f26 | 7.28 | 4.5 |
| tenue #8f9aa7 sobre fondo #0b0d10 | 6.81 | 4.5 |
| tenue #8f9aa7 sobre sup #12161b | 6.35 | 4.5 |
| tenue #8f9aa7 sobre sup2 #1a1f26 | 5.80 | 4.5 |
| acento #4cb4f5 sobre sup | 7.92 | 4.5 |
| acento sobre su fondo tenue (pill) | 6.25 | 4.5 |
| ok #4cc98f sobre sup | 8.70 | 4.5 |
| ok sobre su fondo tenue (pill) | 6.77 | 4.5 |
| aviso #f0b44c sobre sup | 9.81 | 4.5 |
| aviso sobre su fondo tenue (pill) | 7.49 | 4.5 |
| peligro #f57f7f sobre sup | 7.11 | 4.5 |
| peligro sobre su fondo tenue (pill) | 5.74 | 4.5 |
| dormido #b39cf7 sobre sup | 7.80 | 4.5 |
| dormido sobre su fondo tenue (pill) | 6.12 | 4.5 |
| sobre-acento #05192a sobre acento | 7.76 | 4.5 |
| sobre-peligro #1c0a0b sobre peligro | 7.49 | 4.5 |
| borde de un boton #6c7885 sobre fondo | 4.32 | 3 |
| borde de un boton #6c7885 sobre sup | 4.03 | 3 |
| acento (icono, foco) sobre fondo | 8.48 | 3 |

#### Tema claro

| Par | Ratio | Minimo |
|---|---|---|
| texto #0e1216 sobre fondo #f6f7f8 | 17.53 | 4.5 |
| texto #0e1216 sobre sup #ffffff | 18.80 | 4.5 |
| texto #0e1216 sobre sup2 #eff1f4 | 16.62 | 4.5 |
| suave #4c5661 sobre fondo #f6f7f8 | 6.96 | 4.5 |
| suave #4c5661 sobre sup #ffffff | 7.47 | 4.5 |
| suave #4c5661 sobre sup2 #eff1f4 | 6.60 | 4.5 |
| tenue #5a646f sobre fondo #f6f7f8 | 5.61 | 4.5 |
| tenue #5a646f sobre sup #ffffff | 6.02 | 4.5 |
| tenue #5a646f sobre sup2 #eff1f4 | 5.32 | 4.5 |
| acento #076bab sobre sup | 5.68 | 4.5 |
| acento sobre su fondo tenue (pill) | 4.87 | 4.5 |
| ok #12774a sobre sup | 5.58 | 4.5 |
| ok sobre su fondo tenue (pill) | 4.84 | 4.5 |
| aviso #8d5400 sobre sup | 6.18 | 4.5 |
| aviso sobre su fondo tenue (pill) | 5.47 | 4.5 |
| peligro #b9262d sobre sup | 6.22 | 4.5 |
| peligro sobre su fondo tenue (pill) | 5.28 | 4.5 |
| dormido #6c4bd0 sobre sup | 5.91 | 4.5 |
| dormido sobre su fondo tenue (pill) | 5.01 | 4.5 |
| sobre-acento #ffffff sobre acento | 5.68 | 4.5 |
| sobre-peligro #ffffff sobre peligro | 6.22 | 4.5 |
| borde de un boton #7f8a96 sobre fondo | 3.27 | 3 |
| borde de un boton #7f8a96 sobre sup | 3.51 | 3 |
| acento (icono, foco) sobre fondo | 5.29 | 3 |

`--deshabilitado` (2.9:1 oscuro, 2.5:1 claro) solo se usa para adornos, nunca para texto.
Los botones deshabilitados bajan su opacidad a 45%, como pide la norma para controles inactivos.

## Fuentes

| Papel | Familia | Archivo | Por que |
|---|---|---|---|
| Interfaz (todo) | **Onest** (variable, 100-900) | `web/fuentes/onest.woff2` | Sans moderna, un poco redondeada y amable pero precisa. Se lee muy bien a 12-14px, tiene numeros tabulares y no es la Inter de siempre: le da a BlockDeck voz propia. |
| Consola, direcciones, registros | **JetBrains Mono** (variable, 100-800) | `web/fuentes/jetbrains-mono.woff2` | Hecha para leer codigo: el 0 lleva barra, la l y el 1 no se confunden. Clave para IPs, puertos y comandos. |

- Ambas con licencia SIL Open Font License 1.1 (`fuentes/LICENCIA-onest.txt`, `fuentes/LICENCIA-jetbrains-mono.txt`).
- Subconjunto "latin" de Google Fonts (incluye n con tilde, acentos y la raya larga). 34 KB y 40 KB.
- Se sirven desde el propio programa (`/fuentes/<nombre>.woff2`), sin internet, con `font-display: swap`.
- Respaldo: `"Segoe UI Variable Text", "Segoe UI", system-ui, "Ubuntu", "Cantarell", sans-serif` y
  `"Cascadia Mono", "Ubuntu Mono", Consolas, monospace`.

### Escala tipografica

| Token | Tamano | Peso | Uso |
|---|---|---|---|
| `--t-12` | 13px | 500-600 | pills, chips, detalles de tarjetas, ayudas (`.peq`) |
| `--t-13` | 13px | 500 | etiquetas de campos, tablas, botones mini, texto secundario |
| `--t-14` | 14px | 400 / 600 | texto normal y botones (interlineado 1.5) |
| `--t-16` | 15px | 600 | titulos de tarjeta y de seccion (subtitulos) |
| `--t-20` | 18px | 700 | titulo de sub-pantalla de Ajustes, titulo de modal |
| `--t-24` | 20px | 700 | titulo de la pagina, valores de las tarjetas de datos, login |
| `--t-30`, `--t-38` | 22px | 700 | el estado del servidor en Inicio: lo mas grande que hay |

Desde la 1.11 no hay nada mas chico que 13 ni mas grande que 22 (con la letra grande o enorme de Personalizar, todo sube junto).

- Los nombres de los tokens son historicos (por eso el numero no coincide); usa siempre el token, no el numero.
- Cuando algo no cabe, la fila se parte en bloques enteros (etiqueta arriba, control/direccion/botones abajo).
  Nunca se aprieta un texto hasta que queda una palabra por linea; el ingles mide ~30% mas que el espanol.
- Pesos: 400 normal, 500 medio, 600 semi, 700 negrita. Nada mas.
- Titulos con interlineado 1.25 y letra un poco mas junta (-0.01 a -0.025em) cuanto mas grandes.
- Numeros (CPU, RAM, jugadores, tamanos, horas, tablas) con `font-variant-numeric: tabular-nums`
  para que no "bailen" al refrescarse.
- Nada de MAYUSCULAS en etiquetas.

## Espaciado

Base de 4px: `--e-1` 4, `--e-2` 8, `--e-3` 12, `--e-4` 16, `--e-5` 20, `--e-6` 24, `--e-8` 32, `--e-10` 40.

- Entre bloques de una pagina: 24. Dentro de una tarjeta: 16. Entre controles juntos: 8-12.
- Relleno de tarjeta 20, de modal 24, de login 32.

## Radios

| Token | Valor | Uso |
|---|---|---|
| `--r-pixel` | 2px | la marca de la seccion activa y el cuadradito separador |
| `--r-chico` | 3px | avatares, etiquetas de direccion, tooltips |
| `--r-ctl` | 4px | botones, campos, segmentados, orbes |
| `--r-item` | 4px | cosas dentro de tarjetas: cartas, filas, controles de Ajustes, alertas, toasts |
| `--r-tarjeta` | 4px | tarjetas, categorias de Ajustes, desplegables |
| `--r-modal` | 4px | modales y login |
| `--r-pildora` | 4px | pills, chips, pestanas, interruptores |

Casi rectos, como un bloque. En "Cielo y pasto" siguen los de antes (6 a 20px).

## Sombras

| Token | Uso |
|---|---|
| `--sombra-1` | reposo de tarjetas y controles sueltos sobre el fondo |
| `--sombra-2` | hover de lo que se puede tocar (se levanta 2px), barra "Aplicando cambios", login |
| `--sombra-3` | modales y toasts (flotan sobre todo) |
| `--foco` | anillo de 3px alrededor de un campo con foco |
| `--sombra-pieza` | la pieza activa de un segmentado y la perilla del interruptor |

En oscuro las sombras son mas fuertes y con un toque azul muy oscuro; en claro, suaves y azuladas.
Dentro de una tarjeta las cosas no llevan sombra (solo cambian de color). `--sombra-1` solo existe en "Cielo y pasto".

## Movimiento

| Token | Valor | Uso |
|---|---|---|
| `--rapido` | 120ms | colores de hover, aparicion de modal |
| `--medio` | 180ms | entrada de pagina, sub-pantallas, interruptor, levantar tarjetas, toasts |
| `--lento` | 480ms | relleno de barras de progreso |
| `--giro` / `--giro-lento` | 700ms / 2s | circulo de carga |
| `--tarde` | 700ms | lo que solo sale si algo tarda (el texto del logo al abrir) |
| `--senal` | 1400ms | resaltar a donde te llevo un enlace |
| `--ease` | `cubic-bezier(.2,.8,.2,1)` | entrar / responder |
| `--ease-sale` | `cubic-bezier(.4,0,1,1)` | cerrar / salir |

Solo hay movimiento como respuesta a algo que hiciste (abrir, cambiar, confirmar). Con
"reducir movimiento" del sistema se apaga todo menos un giro lento de carga.

## Iconos

De fabrica son **bloques a color** (`js/iconos-color.js`): dibujos propios de 16 x 16, una letra por color (`--px-...`). Van solo donde dicen de que es
algo (menu, Ajustes, insignias, barra de arriba); en los botones sale su version de un color (`js/iconos-bloques.js`, 12 x 12), que tiene que existir
para todos. En Personalizar se cambian por fichas de color, dos tonos, de linea, de bloques, rellenos, minerales o terminal. El logo no se puede cambiar:
es lo que distingue a BlockDeck. Con los nombres del menu a la vista, junto al logo sale "BlockDeck".


Los de [Lucide](https://lucide.dev) 1.94.0 (licencia ISC en `web/LICENCIA-iconos.txt`, que va en el paquete), guardados como
`d` de path en `ICONOS` (`js/base.js`) con nuestros nombres. De linea, sin relleno, rejilla de 24 con 2 de margen, trazo
`--trazo` = 2 con extremos y uniones redondeados, como Lucide. Lo que Lucide no tiene se dibuja con esas mismas reglas
(hoy solo `pcs`, una PC con su torre). Un nombre que no existe sale como `info` y `problemas()` lo nota; `prueba_iconos` revisa
que cada nombre usado exista y que cada dibujo sea valido y quepa.
Tamanos: 18px normal, 20px en la barra izquierda, 14-16px en pills y chips, 16px dentro de botones.

## Capas (como un control sabe su color)

Un boton secundario o un campo toma el color de donde esta, con tres variables:
`--ctl`, `--ctl-hover`, `--ctl-borde`.

| Donde esta | Oscuro | Claro |
|---|---|---|
| sobre el fondo de la pagina | sup2 con borde | blanco con borde |
| dentro de una tarjeta, modal, carta suelta | sup2 | sup2 |
| dentro de algo que ya esta dentro de una tarjeta | sup3 | blanco |

Asi no hacen falta reglas especiales por tema para cada caso.

## Componentes

- **Boton principal** (`.btn`): relleno celeste, texto `--sobre-acento`, alto 36 (mini 34, grande 40: siempre entre 34 y 40),
  radio 4, peso 600 (los demas botones, 500). Hover mas claro (oscuro) o mas oscuro (claro); al presionar se encoge a 97%.
  `.verde` es solo para Prender: celeste, y pasto en "Cielo y pasto". Al final de una tarjeta o ventana va el ultimo, a la derecha: `pie(...)`.
- **Boton secundario** (`.btn.gris`): color de la capa, texto normal.
- **Boton de aviso / peligro** (`.btn.naranja`, `.btn.rojo`): igual que el secundario pero el texto en oro
  o redstone. Dentro de un modal, el boton rojo de confirmar va relleno de redstone.
- **Boton ocupado**: el texto se esconde y gira un circulo; deshabilitado = 45% de opacidad.
- **Campos**: alto 36, radio 4, fondo de la capa; con foco, borde celeste y anillo `--foco`.
  Etiqueta arriba en 13px `--suave`.
- **Interruptor**: pildora de 40x22; apagado gris `--pista`, encendido celeste con la perilla del color del texto sobre acento.
- **Segmentado**: pista hundida (`--pista-seg`) con una pieza activa en relieve (`--seg-activo`).
- **Pestanas**: pildoras; la activa es una pastilla de superficie con sombra 1.
- **Pills de estado**: punto + texto en el color del estado sobre su fondo tenue, 12px semi.
  `ok` (en linea), `aviso`, `critico`, `dormido` (lila). La neutra es gris.
- **Chips**: 24px, fondo de la capa; los de filtro llevan borde y el activo se pinta de celeste tenue.
- **Tarjetas** (`.tarjeta`): superficie 1, borde, radio 4, relleno 20. Titulo 16 semi.
- **Cartas** (`.carta`): radio 4; sueltas sobre la pagina llevan borde; dentro de una tarjeta
  son superficie 2 sin borde. Solo se levanta 2px al pasar el raton lo que se puede tocar entero.
  Pendiente de reinicio = borde punteado oro.
- **Filas** (`.fila`): clave en `--suave` a la izquierda, valor a la derecha con numeros tabulares,
  separadas por una linea `--borde`.
- **Listas** (`.lista`, `.lista-filas`, `.lista-dirs`, `.pasos`): un solo tipo, renglones separados por una linea.
  Nada de cajitas dentro de una tarjeta; suelta en la pagina, `.lista-filas` lleva su propia superficie.
- **Controles de Ajustes** (`.ctl`): alto minimo 48, etiqueta a la izquierda, valor a la derecha,
  en una rejilla de 2 columnas (1 en ventanas angostas).
  Con explicacion (`.opcion-pc`), el texto va dentro de la misma caja, debajo.
- **Categorias de Ajustes**: 64px de alto, icono de 36 en celeste tenue, titulo 14 y descripcion 13, flecha a la derecha.
- **Alertas** (`alerta()`): fondo tenue del estado, icono del color del estado, titulo de una linea y una explicacion corta de 13px.
  **Un solo boton.** Si se puede cerrar, la x va sin borde (`.cerrar`). Lo tecnico y las otras salidas van en "Más opciones".
- **Problema del servidor** (`.diag`): la misma idea en Inicio, con el borde del color del estado; "También pasó" y "Más opciones" van plegados.
- **Sobre una foto de fondo ninguna letra va suelta**: detras de cada texto hay una tarjeta o una placa (`--placa`) que tapa la foto
  (`prueba_personalizar`, `test_sobre_una_foto_ninguna_letra_va_suelta`).
- **Version y novedades**: la version va al pie del menu (`#verApp`; con el menu arriba sale solo si hay otra) y con una nueva solo le sale un punto. Todo lo demas esta en
  Ajustes > Acerca de BlockDeck. Una novedad nunca tapa ni empuja lo del servidor.
- **Al abrir**: el logo (`#arranque`) hasta que Inicio se haya leido. Nunca se dibuja algo que todavia no se sabe (`prueba_arranque`).
- **Modales**: velo oscuro, caja de 480px (820 la ancha), radio 4, relleno 24, sombra 3,
  titulo 20 negrita con un orbe a la izquierda, botones abajo a la derecha (cancelar primero, el principal al final).
  Lo de atras no se alcanza con el teclado; Escape cierra y el foco vuelve al boton que la abrio. Si la accion es
  de peligro, el foco empieza en Cancelar.
- **Avisos**: abajo a la derecha, superficie 1, sombra 3, icono verde (bien) o rojo (mal), sin franja. Los de error
  se quedan hasta cerrarlos y dicen que hacer.
- **Barra "Aplicando cambios..."**: pildora flotante arriba al centro, superficie 3, giro celeste.
- **Consola**: fondo mas hundido que la tarjeta (`--consola-fondo`), JetBrains Mono 15px, prompt `/` celeste.
  Cada linea lleva su hora en una columna tenue; lo tuyo en celeste y lo que fallo en redstone. Si subiste a leer, no baja sola: un boton dice
  cuantas respuestas nuevas hay (`prueba_consola_nueva`).
- **Entrada ("¿Dónde está tu servidor de Minecraft?")**: todas las cajas de la entrada miden 480px (bajan con la
  ventana hasta ~420). Una cosa por pantalla: pasos `.bv-paso` (pregunta, otra PC, instalar, tus servidores).
  - `.bv-tarjetas` / `.bv-tarjeta`: dos tarjetas grandes (152px, icono 52, titulo 16, una linea de 13); una debajo
    de la otra si no caben. Deshabilitada (Mac) va al final.
  - `.bv-fila` / `.bv-entrar`: tus servidores; la fila entera es el boton (etiqueta "Entrar" celeste a la derecha) y la
    papelera `.bv-olvidar` va despues (en el orden de Tab tambien).
  - `.bv-comando`: direccion de descargas y comando de Linux en mono 12, cada uno con su boton "Copiar".
  - `.bv-donde`: en la pantalla del codigo, donde sale el codigo en la otra PC (a la vista, no desplegable).
  - Con muchos servidores la caja no pasa del alto de la ventana: solo la lista se desplaza.
  - `.entrada-marco`: tema arriba a la derecha y aviso de Mojang abajo, fijos en todas las pantallas de la entrada.
  - Seleccion: hover = un paso de superficie (sup2 -> sup3) y borde fuerte; presionado = celeste tenue; foco del
    teclado = anillo celeste de 2px por fuera. Nada se levanta y al abrir ningun boton sale enfocado (el foco va al titulo).
  - Todo lo clicable es boton (fondo/borde) o enlace subrayado (`.enlace-btn`, `summary` de la ayuda).
- **Paso**: `.num-paso`, pildora celeste tenue de 12px encima del titulo ("Paso 1 de 2").
- **Ayuda "?"**: `details.bv-necesito` con `.ayuda-q` (circulo de 20px con "?") y un texto corto; cerrado por defecto.

- **Preguntas y avance** (`js/cambios.js`, `js/avance.js`): si nadie juega, lo que reinicia se hace sin
  preguntar; con gente, una sola pregunta. Lo que borra o pierde datos pregunta siempre. Un trabajo largo
  sale en `conAvance()`: titulo, pasos y barra. La barra solo sale con un porcentaje medido de verdad
  (`/api/avance`); si no se puede medir, van solo los pasos.
- **Piezas** (`js/piezas.js`): todo lo que se pone, se quita o se mueve en Inicio, en la barra de arriba y en la franja de abajo sale de
  una sola lista, `PIEZAS`: nombre, icono, donde cabe y sus tamaños (chica, mitad, entera). En Inicio, tu servidor y los problemas van
  siempre arriba; debajo, `.inicio-tarjetas`: cada pieza crece hasta llenar su renglon, asi que nunca queda un hueco. Una pieza nueva se
  agrega a `PIEZAS` y a `Tarjetas.crear()` (o a `Franja.dato()` si es un dato). Los avisos (calor, se duerme, sin conexion) no son piezas:
  salen siempre. La lista para ordenarlas es `EditorPiezas.lista(zona)`: raton, flechas y botones.
- **Temas** (`js/temas.js`, `js/temas-panel.js`, `app/gustos.py`): un `.blocktheme` es JSON con valores de una lista cerrada; la ventana y Python
  revisan lo mismo (`prueba_temas`). Las opciones estan una sola vez, en `js/opciones.js`, y las leen los dos. Nunca lleva CSS, enlaces, idioma ni
  datos de la persona. Se ve antes de ponerlo (`Temas.probar`), siempre hay Deshacer, y sus botones con comandos esperan a que el dueño acepte cada uno.
- **Medidas propias** (los deslizadores de Formas y fondo): cambian los tokens `--r-*`, `--ancho-borde`, `--sombra-propia`, `--opaco` y `--aire`; vacias, manda el estilo.
- **Partes ocultas** (`data-sin` en `<body>`): cada una lleva su regla en `app.css`. Un error grave o la falta de conexion salen siempre, aunque el encabezado este oculto.
- **Un tema llega a todo.** Un color puesto a mano en `app.css` es un hueco: usa un token que salga de los colores por funcion (`js/paleta.js`), y si
  sale de otro token (`--ctl`, `--foco`), definelo en `body`, no en `:root`, o se queda con los del tema claro. `prueba_aspecto.PruebaTemaExtremo` pone un
  tema que lo cambia todo y recorre la app. No viajan a proposito: el logo y el nombre, el tamano de letra, el idioma, el movimiento, los sonidos propios y el QR.
- **El primer instante** (`primerCuadro`, `js/arranque.js`) sale ya con el fondo del tema, y la ventana nace de ese color (`ventanas.color_ventana`).
- **Deshacer y Rehacer** (`js/cambios-gusto.js`) valen para todo Personalizar, con botones y con Ctrl+Z y Ctrl+Y.
- **Sonidos** (`js/sonidos.js`): apagados de fabrica; nunca son el unico aviso de algo.
- **Temas listos** (`TEMAS_LISTOS`): los que vienen con BlockDeck. Solo cambian como se ve; el menu y las piezas de cada quien se quedan.
- **Avanzado** (Ajustes, el ultimo grupo): lo tecnico va solo ahi (cargador de mods, distancias, todos los ajustes, archivos, rendimiento).
  Como se ve BlockDeck (Inicio, el menu y las barras tambien) va entero en Personalizar: no se manda a Avanzado.
- **Opciones** (`botonOpciones` en `js/grupos.js`): lo que se hace poco con una cosa de una lista va detras de un solo boton, cada accion con su nombre. Nada de filas de iconos sin texto.
- **Menu a la izquierda, arriba o abajo** (`body[data-menu]`): acostado mide `--riel-alto`; lo que use `100vh` tiene que restarlo.
- **Botones, tarjetas, iconos y letra** (`js/aspecto.js`): cada opcion es un `data-...` en `<body>` que solo cambia reglas de `app.css`. Los
  colores propios pasan por `js/paleta.js`, que los corrige hasta que todo se lea.
  Las filas que se ordenan llevan flechas (`moverFila()`), no se arrastran: asi sirven con teclado.
- **Tus botones** (`js/botones.js`): todos iguales y grises, con el nombre que les puso la persona (no se traduce).
- **Avisos** (`js/panel-avisos.js`): una tabla de interruptores, que pasa contra donde se avisa.

## Donde va cada boton

En toda fila de botones (pie de un grupo, ventana, cabecera de tarjeta, barra de una pagina):

- El **principal** va a la **derecha**, en color, y hay uno solo. Los demas son grises (`gris`) y van a su izquierda.
- **Borrar, quitar o descartar** va en el **otro extremo**, a la izquierda, separado del resto (24 px o mas).
  En una ventana que pregunta "¿seguro?", el rojo es el que confirma: ahi si va a la derecha.
- Nunca dos botones pegados: entre uno y otro, 8 px o mas.
- Los botones de solo icono (cerrar una tarjeta, subir, bajar) y los segmentos no cuentan para el orden.

`problemas()` (`REGLA_BOTONES` en `app/pruebas/falso/navegador.py`) lo revisa en todas las pantallas de `prueba_interfaz`.

## Apariencia (Ajustes > Apariencia)

Color, tamano de letra, espacio y brillo se guardan en esta PC (`localStorage`, como el tema) y son un `data-...` en
`<body>` que **solo cambia tokens** (bloque "Ajustes > Apariencia" al final de `app.css`). Lo normal no pone ningun
`data-...`: se ve exactamente como siempre. Un estilo nuevo que use tokens ya funciona con todas las opciones.

| Color | Oscuro | Peor contraste | Claro | Peor contraste |
|---|---|---|---|---|
| Celeste | `#4cb4f5` | 4.99 | `#076bab` | 4.56 |
| Turquesa | `#3ec8c4` | 5.49 | `#0a7178` | 4.63 |
| Verde | `#62cf7e` | 5.70 | `#1d7539` | 4.61 |
| Morado | `#c293f7` | 4.83 | `#7b3ec6` | 5.04 |
| Rosa | `#f590c4` | 5.26 | `#b0256e` | 5.06 |
| Naranja | `#f79d55` | 5.38 | `#a04708` | 4.96 |

- **Letra**: Normal, Grande (+2 px) y Muy grande (+4 px), con botones un poco mas altos. Con letra grande los nombres
  largos bajan a otra linea en vez de terminar en puntos suspensivos.
- **Espacio**: Poco, Normal y Mucho cambian `--e-2` a `--e-10`.
- **Estilo**: Panel de pizarra (el normal) o Cielo y pasto (el de antes).
- **Brillo y cielo** (solo con Cielo y pasto): Nada (fondo liso, botones planos), Suave (lo de siempre) y Mas (cielo y brillo mas fuertes; el
  texto apagado se oscurece un poco para seguir leyendose).
- `prueba_apariencia.py` mide cada color en los dos temas y busca texto cortado con la letra mas grande en 1040x700.

## Tu servidor, tu marca (Ajustes > Mundo y reglas)

- **Color del servidor**: los mismos 6 colores; un aro en su imagen (Inicio y listas) y en el boton de arriba. Se pone
  `data-acento` solo en esas cosas, nunca en `<body>`: la app sigue con el color de Apariencia.
- **Mensaje con colores**: los 16 de Minecraft son datos del juego, no de la paleta: viven en `js/marca.js`
  (`COLORES_JUEGO`) y la vista previa usa `--juego-fondo` en los dos temas.
- **Plantillas**: botones `.opcion` en tres columnas; la que coincide con lo que hay lleva la pastilla "En uso".

## Reglas para cambiar algo

1. Si necesitas un color o tamano nuevo, primero mira si ya hay un token. Si no, agregalo en los dos temas.
2. Comprueba el contraste con el script y anota el ratio aqui.
3. Nada de `<style>`, `style=""` ni `onclick=""` en el HTML (la politica de seguridad lo bloquea).
4. Nada de degradados, desenfoques ni brillos en el estilo nuevo (lo cuida `prueba_estilo`). Un cambio de aspecto se mira en los dos estilos.
5. `prueba_css.py` falla con un tamano, radio, duracion o color suelto, y con un par de colores sin contraste.
   `prueba_accesible.py` pasa axe-core por todas las pantallas en los dos temas y las recorre con el teclado.

## Anexo: script para medir contraste

```python
def lum(h):
    r, g, b = [int(h.lstrip("#")[i:i+2], 16) / 255 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

def mezcla(color, fondo, alfa):   # color con transparencia encima de un fondo
    c, f = color.lstrip("#"), fondo.lstrip("#")
    return "#" + "".join("%02x" % round(int(c[i:i+2], 16) * alfa + int(f[i:i+2], 16) * (1 - alfa)) for i in (0, 2, 4))

def contraste(a, b):
    la, lb = sorted([lum(a), lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)

print(round(contraste("#f2f4f7", "#0b0d10"), 2))                        # texto oscuro: 17.66
```
