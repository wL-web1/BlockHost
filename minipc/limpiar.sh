#!/bin/bash
# BlockHost - Quitar todo lo que no necesita un servidor de Minecraft manejado por SSH.
#   ./limpiar.sh            -> SOLO MUESTRA lo que se borraria (no cambia nada)
#   ./limpiar.sh --ejecutar -> lo borra de verdad
set -e
MODO="${1:-}"

# Paquetes que NUNCA deben borrarse
PROTEGIDOS="openssh-server network-manager sudo systemd openjdk-21-jre-headless curl ca-certificates zram-tools"

# Paquetes de escritorio y apps que un servidor no usa
QUITAR="mint-meta-cinnamon mint-meta-codecs mint-meta-core cinnamon cinnamon-core cinnamon-common
nemo lightdm slick-greeter lightdm-settings xserver-xorg-core xserver-xorg xorg xwayland
firefox thunderbird libreoffice-core libreoffice-common hexchat transmission-gtk
celluloid rhythmbox hypnotix warpinator webapp-manager timeshift drawing pix xreader xviewer
xed gnome-calculator simple-scan gnome-disk-utility baobab gnome-logs seahorse
system-config-printer cups cups-browsed cups-daemon hplip sane-utils printer-driver-all
bluez blueman avahi-daemon modemmanager whoopsie kerneloops apport
mintupdate mintreport mintwelcome mintstick mintbackup sticky onboard redshift-gtk
speech-dispatcher orca brltty gnome-keyring flatpak packagekit fwupd
gnome-online-accounts evolution-data-server tracker tracker-miner-fs
plymouth plymouth-theme-mint pulseaudio pipewire wireplumber
mint-meta-xfce xfce4 xfce4-session xfwm4 xfdesktop4 xfce4-panel xfce4-settings xfce4-power-manager
xfce4-notifyd xfce4-terminal xfce4-screensaver thunar xfce4-goodies parole ristretto
mousepad catfish lightdm-gtk-greeter xserver-xorg-video-all xserver-xorg-input-all"

# Quedarse solo con los paquetes que estan instalados
INSTALADOS=""
for p in $QUITAR; do
  dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" && INSTALADOS="$INSTALADOS $p"
done

echo "=== Asegurando paquetes esenciales ==="
sudo apt-get update -qq
sudo apt-get install -y -qq openjdk-21-jre-headless openssh-server network-manager zram-tools >/dev/null
sudo apt-mark manual $PROTEGIDOS >/dev/null 2>&1 || true

echo "=== Simulando borrado ==="
SIM=$(sudo apt-get -s remove $INSTALADOS 2>/dev/null; sudo apt-get -s autoremove 2>/dev/null)
BORRARIA=$(echo "$SIM" | awk '/^Purg|^Remv/{print $2}' | sort -u)
echo "$BORRARIA" | column -c 120
echo "Total: $(echo "$BORRARIA" | grep -c .) paquetes"

# Freno de seguridad: si algo esencial aparece en la lista, no seguir
for p in $PROTEGIDOS openjdk-21-jre openjdk-21-jdk google-chrome-stable chromium chromium-browser; do
  if echo "$BORRARIA" | grep -qx "$p"; then
    echo "ALTO: se borraria '$p', que es esencial. No se hizo nada."; exit 1
  fi
done

if [ "$MODO" != "--ejecutar" ]; then
  echo
  echo "Esto fue solo una SIMULACION. Para borrar de verdad: ./limpiar.sh --ejecutar"
  exit 0
fi

echo "=== Respaldo del servidor antes de limpiar ==="
cd ~
tar czf ~/novamc-respaldo-$(date +%F).tar.gz minecraft-server viaproxy 2>/dev/null || \
  tar czf ~/novamc-respaldo-$(date +%F).tar.gz minecraft-server
ls -lh ~/novamc-respaldo-*.tar.gz

echo "=== Quitando escritorio y apps ==="
sudo systemctl set-default multi-user.target
command -v flatpak >/dev/null && flatpak list --app --columns=application > ~/flatpaks-quitados.txt 2>/dev/null || true
command -v flatpak >/dev/null && flatpak uninstall -y --all 2>/dev/null || true
# Guardar la lista para poder reinstalar todo con un solo comando
echo "$BORRARIA" > ~/paquetes-quitados.txt
cat > ~/restaurar-escritorio.sh <<'RES'
#!/bin/bash
# Reinstala todo lo que quito limpiar.sh y vuelve a arrancar con escritorio
sudo apt-get update
xargs -a ~/paquetes-quitados.txt sudo apt-get install -y
sudo systemctl set-default graphical.target
echo "Listo. Reinicia con: sudo reboot"
RES
chmod +x ~/restaurar-escritorio.sh
# "remove" (no "purge"): se conservan las configuraciones para reinstalar despues
sudo apt-get remove -y $INSTALADOS
sudo apt-get autoremove -y
sudo apt-get clean

echo "=== Borrando archivos innecesarios ==="
# ~/geyser NO se borra: Geyser-Fabric no esta en mods/, puede hacer falta para Bedrock
rm -rf ~/.cache/* ~/.local/share/Trash/* ~/.thumbnails 2>/dev/null || true
sudo journalctl --vacuum-size=50M

echo
echo "Archivos que quedan en ~/Descargas (playit-linux-amd64 SE NECESITA):"
ls -lh ~/Descargas 2>/dev/null || true
echo
df -h / ; free -h
echo "Listo. Reinicia con: sudo reboot"
