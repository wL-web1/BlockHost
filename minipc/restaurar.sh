#!/bin/bash
# BlockDeck - restaura el MUNDO desde un respaldo (el "Ctrl+Z" grande).
# Se ejecuta como root desde la app:  restaurar.sh ~/respaldos/novamc-AAAA-MM-DD_HHMM.tar.gz
# El mundo actual NO se borra: se guarda como world-antes-de-restaurar-FECHA (quedan las de los ultimos 7 dias, y siempre la mas nueva).
# En Paper y Spigot el Nether y el End van aparte (world_nether, world_the_end): vuelven tambien, si estan en el respaldo.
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
# un programa del usuario (un mod, por ejemplo) puede cambiar una carpeta por un enlace a /etc:
# root solo mueve y borra lo que de verdad cuelga de la casa del usuario
en_su_casa() {
  local base r
  base=$(realpath -e "/home/$USUARIO") || return 1
  for r in "$CASA" "$SRV"; do
    [ ! -L "$r" ] && [ "$(realpath -e "$r")" = "$base${r#/home/$USUARIO}" ] || return 1
  done
}
no_es_suya() { echo "La carpeta del servidor no es tuya o es un enlace. No se cambió nada."; exit 1; }
en_su_casa || no_es_suya
SERVICIO=$(python3 -c "import json;print(json.load(open('$CASA/BlockHost/config.json')).get('servicio') or 'minecraft')" 2>/dev/null || echo minecraft)
[ -z "$ID" ] || SERVICIO=minecraft-$ID
# el config lo puede cambiar cualquier programa del usuario: root solo toca servicios de Minecraft
[[ "$SERVICIO" =~ ^(minecraft|mc)(-[a-z0-9_-]{1,32})?$ ]] || SERVICIO=minecraft
[ -f "$ARCHIVO" ] || { echo "Ese respaldo ya no está: $ARCHIVO"; exit 1; }
# el mismo candado que respaldo.py: un respaldo diario no corre a mitad de restaurar, ni al reves
CANDADO=$CASA/BlockHost/respaldo.lock
sudo -u $USUARIO mkdir -p "$CASA/BlockHost"
sudo -u $USUARIO touch "$CANDADO"
{ [ -f "$CANDADO" ] && [ ! -L "$CANDADO" ]; } || no_es_suya
exec 9<"$CANDADO"
flock -n 9 || { echo "Ya se está haciendo un respaldo. Espera a que termine."; exit 1; }
MUNDO=$(grep -E '^level-name=' "$SRV/server.properties" | head -n 1 | cut -d= -f2-)
MUNDO=${MUNDO%$'\r'}
MUNDO=${MUNDO:-world}
[[ "$MUNDO" =~ ^[A-Za-z0-9_][A-Za-z0-9_\ .-]{0,63}$ ]] || { echo "El nombre del mundo no es válido."; exit 1; }
FECHA=$(date +%Y%m%d-%H%M%S)
TMP=$(mktemp -d "$CASA"/.restaurar-XXXXXX)
chown $USUARIO:$USUARIO "$TMP"
ANTES="-antes-de-restaurar-$FECHA"
DIMS=("$MUNDO" "${MUNDO}_nether" "${MUNDO}_the_end")
CAMBIADOS=()
ESTABA=""
CAMBIANDO=""
al_salir() {
  local codigo=$? d
  trap '' HUP INT TERM PIPE      # nada interrumpe el arreglo
  set +e
  if [ -n "$CAMBIANDO" ]; then
    if en_su_casa; then
      for d in ${CAMBIADOS[@]+"${CAMBIADOS[@]}"}; do
        rm -rf "$SRV/$d"          # si no habia nada antes, lo que hay es del respaldo
        [ ! -e "$SRV/$d$ANTES" ] || mv -T "$SRV/$d$ANTES" "$SRV/$d"
      done
    fi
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
  sudo -u $USUARIO tar xzf - -C "$TMP" --wildcards --exclude="$CARPETA/*-antes-de-restaurar-*" "$CARPETA/$MUNDO*"; } 3>&1
[ -f "$TMP/$CARPETA/$MUNDO/level.dat" ] || { echo "El respaldo no tiene un mundo. No se cambió nada."; exit 1; }
sync -f "$TMP" 2>/dev/null || sync      # si se va la luz despues del cambio, el mundo restaurado ya esta en el disco

avance apagar
echo "2/4 Apagando el servidor..."
if systemctl is-active --quiet "$SERVICIO"; then ESTABA=1; fi
CAMBIANDO=1
systemctl stop "$SERVICIO"

avance cambiar
echo "3/4 Cambiando el mundo (el actual se guarda como $MUNDO$ANTES)..."
en_su_casa || no_es_suya          # otra vez: pudo cambiar mientras se sacaba el respaldo
for d in "${DIMS[@]}"; do
  [ -d "$TMP/$CARPETA/$d" ] || continue
  if [ -e "$SRV/$d" ] || [ -L "$SRV/$d" ]; then mv -T "$SRV/$d" "$SRV/$d$ANTES"; fi
  CAMBIADOS+=("$d")
  mv -T "$TMP/$CARPETA/$d" "$SRV/$d"
done
CAMBIANDO=""
# quedan la mas nueva y las de esta semana (como en respaldo.py): quien restaura el equivocado, restaura otro enseguida
LIMITE=$(date -d '7 days ago' +%Y%m%d-%H%M%S)
shopt -s nullglob
for d in "${DIMS[@]}"; do
  copias=("$SRV/$d-antes-de-restaurar-"*)
  for ((i = 0; i < ${#copias[@]} - 1; i++)); do
    if [[ "${copias[$i]##*-antes-de-restaurar-}" < "$LIMITE" ]]; then rm -rf -- "${copias[$i]}"; fi
  done
done
shopt -u nullglob

if [ -n "$ESTABA" ]; then
  avance prender
  echo "4/4 Prendiendo el servidor..."
  systemctl start "$SERVICIO"
fi
echo "Mundo restaurado desde $(basename "$ARCHIVO")."
