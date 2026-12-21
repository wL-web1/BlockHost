#!/bin/bash
# BlockHost - restaura el MUNDO desde un respaldo (el "Ctrl+Z" grande).
# Se ejecuta como root desde la app:  restaurar.sh ~/respaldos/novamc-AAAA-MM-DD_HHMM.tar.gz
# El mundo actual NO se borra: se guarda como world-antes-de-restaurar-FECHA.
# Si algo falla a mitad, el mundo de antes vuelve a su sitio y el servidor se prende si estaba prendido.
set -euo pipefail
ARCHIVO="$1"
# el usuario y el servidor salen de la ruta: /home/USUARIO/respaldos/novamc-....tar.gz es del primero;
# los de otro servidor estan en /home/USUARIO/BlockHost/servidores/ID/respaldos/ (ver perfil.py)
CARPETA=minecraft-server
if [[ "$ARCHIVO" =~ ^/home/([a-z_][a-z0-9_-]{0,31})(/BlockHost/servidores/[a-z0-9][a-z0-9-]{0,23})?/respaldos/novamc-[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{4}\.tar\.gz$ ]]; then
  USUARIO="${BASH_REMATCH[1]}"
  CASA="/home/$USUARIO${BASH_REMATCH[2]}"
  ID="${BASH_REMATCH[2]##*/}"
else
  echo "Ese archivo no es un respaldo: $ARCHIVO"; exit 1
fi
id "$USUARIO" >/dev/null 2>&1 || { echo "No existe el usuario $USUARIO en esa PC."; exit 1; }
SRV=$CASA/$CARPETA
SERVICIO=$(python3 -c "import json;print(json.load(open('$CASA/BlockHost/config.json')).get('servicio') or 'minecraft')" 2>/dev/null || echo minecraft)
[ -z "$ID" ] || SERVICIO=minecraft-$ID
# el config lo puede cambiar cualquier programa del usuario: root solo toca servicios de Minecraft
[[ "$SERVICIO" =~ ^(minecraft|mc)(-[a-z0-9_-]{1,32})?$ ]] || SERVICIO=minecraft
[ -f "$ARCHIVO" ] || { echo "Ese respaldo ya no está: $ARCHIVO"; exit 1; }
MUNDO=$(grep -E '^level-name=' "$SRV/server.properties" | head -n 1 | cut -d= -f2-)
MUNDO=${MUNDO%$'\r'}
MUNDO=${MUNDO:-world}
[[ "$MUNDO" =~ ^[A-Za-z0-9_][A-Za-z0-9_\ .-]{0,63}$ ]] || { echo "El nombre del mundo no es válido."; exit 1; }
FECHA=$(date +%Y%m%d-%H%M%S)
TMP=$(mktemp -d "$CASA"/.restaurar-XXXXXX)
chown $USUARIO:$USUARIO "$TMP"
ANTES="$SRV/$MUNDO-antes-de-restaurar-$FECHA"
ESTABA=""
CAMBIANDO=""
al_salir() {
  local codigo=$?
  trap '' HUP INT TERM PIPE      # nada interrumpe el arreglo
  set +e
  if [ -n "$CAMBIANDO" ]; then
    if [ -e "$ANTES" ]; then rm -rf "$SRV/$MUNDO"; mv "$ANTES" "$SRV/$MUNDO"; fi
    [ -z "$ESTABA" ] || systemctl start "$SERVICIO"
    echo "No se pudo cambiar el mundo. Quedó el de antes."
  fi
  rm -rf "$TMP"
  exit $codigo
}
trap al_salir EXIT
trap 'exit 1' HUP INT TERM

# por donde va, para la barra de la app (ver avance.py)
avance() { printf '@@AVANCE {"paso": "%s"}\n' "$1"; }

echo "1/4 Revisando el respaldo..."
# avance.py pasa el archivo tal cual y cuenta lo que lleva por stderr, que aqui sale junto con lo demas
{ sudo -u $USUARIO python3 "/home/$USUARIO/BlockHost/avance.py" sacar "$ARCHIVO" 2>&3 |
  sudo -u $USUARIO tar xzf - -C "$TMP" "$CARPETA/$MUNDO"; } 3>&1
[ -f "$TMP/$CARPETA/$MUNDO/level.dat" ] || { echo "El respaldo no tiene un mundo. No se cambió nada."; exit 1; }
sync -f "$TMP" 2>/dev/null || sync      # si se va la luz despues del cambio, el mundo restaurado ya esta en el disco

avance apagar
echo "2/4 Apagando el servidor..."
if systemctl is-active --quiet "$SERVICIO"; then ESTABA=1; fi
CAMBIANDO=1
systemctl stop "$SERVICIO"

avance cambiar
echo "3/4 Cambiando el mundo (el actual se guarda como $MUNDO-antes-de-restaurar-$FECHA)..."
if [ -e "$SRV/$MUNDO" ]; then mv "$SRV/$MUNDO" "$ANTES"; fi
mv "$TMP/$CARPETA/$MUNDO" "$SRV/$MUNDO"
CAMBIANDO=""

avance prender
echo "4/4 Prendiendo el servidor..."
systemctl start "$SERVICIO"
echo "Mundo restaurado desde $(basename "$ARCHIVO")."
