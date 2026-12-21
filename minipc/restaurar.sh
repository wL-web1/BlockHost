#!/bin/bash
# BlockHost - restaura el MUNDO desde un respaldo (el "Ctrl+Z" grande).
# Se ejecuta como root desde la app:  restaurar.sh ~/respaldos/novamc-AAAA-MM-DD_HHMM.tar.gz
# El mundo actual NO se borra: se guarda como world-antes-de-restaurar-FECHA.
set -euo pipefail
ARCHIVO="$1"
# el usuario sale de la ruta del respaldo: /home/USUARIO/respaldos/novamc-....tar.gz
if [[ "$ARCHIVO" =~ ^/home/([a-z_][a-z0-9_-]{0,31})/respaldos/novamc-[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{4}\.tar\.gz$ ]]; then
  USUARIO="${BASH_REMATCH[1]}"
else
  echo "Ese archivo no es un respaldo: $ARCHIVO"; exit 1
fi
id "$USUARIO" >/dev/null 2>&1 || { echo "No existe el usuario $USUARIO en esa PC."; exit 1; }
SRV=/home/$USUARIO/minecraft-server
SERVICIO=$(python3 -c "import json;print(json.load(open('/home/$USUARIO/BlockHost/config.json')).get('servicio') or 'minecraft')" 2>/dev/null || echo minecraft)
# el config lo puede cambiar cualquier programa del usuario: root solo toca servicios de Minecraft
[[ "$SERVICIO" =~ ^(minecraft|mc)(-[a-z0-9_-]{1,32})?$ ]] || SERVICIO=minecraft
[ -f "$ARCHIVO" ] || { echo "Ese respaldo ya no está: $ARCHIVO"; exit 1; }
MUNDO=$(grep -E '^level-name=' "$SRV/server.properties" | head -n 1 | cut -d= -f2-)
MUNDO=${MUNDO%$'\r'}
MUNDO=${MUNDO:-world}
[[ "$MUNDO" =~ ^[A-Za-z0-9_][A-Za-z0-9_\ .-]{0,63}$ ]] || { echo "El nombre del mundo no es válido."; exit 1; }
FECHA=$(date +%Y%m%d-%H%M%S)
TMP=$(mktemp -d /home/$USUARIO/.restaurar-XXXXXX)
chown $USUARIO:$USUARIO "$TMP"

echo "1/4 Revisando el respaldo..."
sudo -u $USUARIO tar xzf "$ARCHIVO" -C "$TMP" "minecraft-server/$MUNDO"
[ -f "$TMP/minecraft-server/$MUNDO/level.dat" ] || { echo "El respaldo no tiene un mundo. No se cambió nada."; rm -rf "$TMP"; exit 1; }

echo "2/4 Apagando el servidor..."
systemctl stop "$SERVICIO"

echo "3/4 Cambiando el mundo (el actual se guarda como $MUNDO-antes-de-restaurar-$FECHA)..."
mv "$SRV/$MUNDO" "$SRV/$MUNDO-antes-de-restaurar-$FECHA"
mv "$TMP/minecraft-server/$MUNDO" "$SRV/$MUNDO"
rm -rf "$TMP"

echo "4/4 Prendiendo el servidor..."
systemctl start "$SERVICIO"
echo "Mundo restaurado desde $(basename "$ARCHIVO")."
