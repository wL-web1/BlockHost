/* La UNICA lista de lo que se puede personalizar. La usan la ventana (apariencia.js, personalizar.js, temas.js), Python (gustos.py revisa con ella
   los archivos .blocktheme) y el estudio de la pagina web. Agregar una opcion es agregar una linea aqui, su CSS en app.css y sus traducciones.
   Lo de adentro es JSON puro (comillas dobles, sin comentarios): Python lo lee asi.
   - apariencia y gustos: clave -> [valor, nombre]. En gustos, el primero es el de fabrica.
   - deslizadores: clave -> [nombre, minimo, maximo, paso, unidad]. Sin mover vale "": manda el estilo.
   - partes: lo que se puede ocultar dentro de Inicio. Lo que no esta aqui no se puede ocultar (los errores graves, por ejemplo).
   - nuevo: lo que trajo cada version de los temas (la 3 es de la 1.9; la 4, de la 1.12; la 5, de la 1.12.1). Un tema se escribe con la mas vieja que lo entiende. */
"use strict";
const LISTA_OPCIONES = {
  "version": 5,
  "versiones": [2, 3, 4, 5],
  "apariencia": {
    "estilo": [["pizarra", "Panel de pizarra"], ["cielo", "Cielo y pasto"]],
    "acento": [["celeste", "Celeste"], ["turquesa", "Turquesa"], ["verde", "Verde"], ["morado", "Morado"], ["rosa", "Rosa"], ["naranja", "Naranja"], ["azul", "Azul"], ["rojo", "Rojo"], ["oro", "Oro"]],
    "espacio": [["junto", "Compacta"], ["normal", "Equilibrada"], ["amplio", "Espaciosa"]],
    "aero": [["nada", "Nada"], ["suave", "Suave"], ["mas", "Más"]]
  },
  "gustos": {
    "menuLugar": [["izquierda", "A la izquierda"], ["arriba", "Arriba"], ["abajo", "Abajo"]],
    "menuNombres": [["auto", "Automático"], ["siempre", "Siempre"], ["nunca", "Nunca"]],
    "versionLugar": [["ajustes", "Abajo de Ajustes"], ["ayuda", "Arriba de Ayuda"], ["oculta", "No mostrar"]],
    "fondo": [["cielo", "Normal"], ["liso", "Liso"], ["degradado", "Degradado"], ["cuadricula", "Cuadrícula"], ["puntos", "Puntos"], ["imagen", "Tu imagen"]],
    "imagenModo": [["cubrir", "Llenar"], ["centro", "Al centro"], ["repetir", "Repetir"]],
    "botonForma": [["solido", "Sólidos"], ["contorno", "Solo el borde"], ["relieve", "Con relieve"]],
    "botonEsquinas": [["normal", "Normales"], ["rectas", "Rectas"], ["suaves", "Suaves"], ["pildora", "Redondas"]],
    "tarjeta": [["plana", "Con borde"], ["elevada", "Con sombra"], ["cristal", "Cristal"], ["compacta", "Compactas"]],
    "iconos": [["color", "Bloques a color"], ["fichas", "Fichas de color"], ["tonos", "Dos tonos"], ["tecnico", "De línea"], ["bloques", "De bloques"], ["clasico", "Rellenos"], ["minerales", "Minerales"], ["terminal", "Terminal retro"]],
    "tipo": [["onest", "Normal"], ["consola", "De consola"], ["pc", "La de tu PC"], ["redonda", "Redondeada"], ["clara", "Muy legible"], ["moderna", "Moderna"], ["bloques", "De bloques"]],
    "tipoNumeros": [["consola", "De consola"], ["igual", "Igual que lo demás"]],
    "esquinas": [["redondas", "Redondas"], ["rectas", "Rectas"]],
    "ancho": [["normal", "Normal"], ["amplio", "Amplio"]],
    "cursor": [["normal", "El de siempre"], ["bloques", "De bloques"]],
    "dibujosVacios": [["color", "A color"], ["tema", "Con tus colores"], ["oculto", "No mostrar"]],
    "avatares": [["variados", "Variados"], ["acento", "Del color principal"]],
    "cieloColores": [["siempre", "Los de siempre"], ["tema", "Con tus colores"]],
    "modo": [["los-dos", "Claro y oscuro"], ["oscuro", "Oscuro"], ["claro", "Claro"]],
    "encabezado": [["gigante", "Botón grande"], ["botones", "Dibujo y botones"], ["nombre", "Nombre grande"]],
    "dibujo": [["foto", "Tu foto con luz"], ["mineral", "Bloque de mineral"]],
    "fotoTamano": [["grande", "Grande"], ["enorme", "Muy grande"], ["chica", "Chica"]],
    "enGrande": [["nombre", "El nombre"], ["estado", "Si está prendido"]],
    "encabezadoLugar": [["arriba", "Arriba"], ["abajo", "Abajo"], ["oculto", "No mostrar"]],
    "comoEntrar": [["lista", "Todas, en lista"], ["grande", "Una, en grande"]],
    "medidas": [["grafica", "Con gráfica"], ["barra", "Con barra"], ["juntas", "Juntas en una tarjeta"], ["compacta", "Solo el número"]],
    "sepasLugar": [["abajo", "Al final"], ["arriba", "Al principio"], ["oculto", "No mostrar"]],
    "sonido": [["suave", "Suave"], ["bloques", "Bloques"], ["retro", "Retro"]]
  },
  "deslizadores": {
    "redondeo": ["Redondeo", 0, 28, 1, "px"],
    "borde": ["Grosor del borde", 0, 4, 1, "px"],
    "sombra": ["Sombra", 0, 100, 5, "%"],
    "transparencia": ["Transparencia", 0, 60, 5, "%"],
    "aire": ["Espacio entre tarjetas", 4, 40, 2, "px"],
    "velo": ["Cuánto se apaga la imagen", 30, 95, 5, "%"]
  },
  "partes": [["mineral", "El dibujo de tu servidor"], ["nombre", "Nombre del servidor"], ["datos", "Versión y tiempo prendido"], ["quienes", "Si tus amigos pueden entrar"], ["direcciones", "Las otras direcciones"],
    ["invitar", "Botón Invitar"], ["ver-jugadores", "Botón Ver jugadores"], ["ver-respaldos", "Botón Ver respaldos"], ["ver-mundos", "Botón Ver mundos"], ["ver-ayudantes", "Botón Ver ayudantes"]],
  "menu": ["jugadores", "mundo", "contenido", "deshacer", "consola", "ayudantes"],
  "roles": ["fondo", "tarjetas", "menu", "consola", "borde", "texto", "suave", "acento", "ok", "aviso", "peligro", "info", "dormido"],
  "zonas": ["inicio", "arriba", "abajo"],
  "tamanos": [1, 2, 4],
  "nuevo": {
    "3": {
      "claves": ["cursor", "encabezado", "encabezadoLugar", "comoEntrar", "medidas", "sepasLugar", "sonido", "partesOcultas", "redondeo", "borde", "sombra", "transparencia", "aire"],
      "valores": { "iconos": ["minerales", "terminal"], "tipo": ["redonda", "clara", "moderna", "bloques"] }
    },
    "4": {
      "claves": ["dibujo", "enGrande", "versionLugar", "tipoNumeros", "imagenModo", "dibujosVacios", "avatares", "cieloColores", "modo", "velo"],
      "valores": { "iconos": ["color", "fichas", "tonos"] },
      "roles": ["menu", "consola", "borde", "suave", "info", "dormido"]
    },
    "5": {
      "claves": ["fotoTamano"],
      "valores": {}
    }
  }
};
