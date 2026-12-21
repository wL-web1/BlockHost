#!/bin/bash
# BlockHost - mejoras de seguridad del servidor.
# Ejecutar en el servidor:  ~/BlockHost/seguridad.sh
set -e

echo "== 1. SSH solo desde la red de tu casa (no desde Internet)"
RED=$(ip -4 route | awk '/proto kernel/ && /src/ {print $1; exit}')
[ -n "$RED" ] || { echo "No encontré la red de tu casa. Revisa el cable o el WiFi."; exit 1; }
sudo ufw allow from "$RED" to any port 22 proto tcp comment "SSH LAN" >/dev/null
sudo ufw delete allow 22/tcp >/dev/null 2>&1 || true
sudo ufw status | tail -n +4

echo "== 2. Ajustes de SSH más seguros"
printf "PermitRootLogin no\nX11Forwarding no\nMaxAuthTries 3\nLoginGraceTime 30\n" | \
  sudo tee /etc/ssh/sshd_config.d/10-novamc.conf >/dev/null
sudo sshd -t && sudo systemctl reload ssh
sudo sshd -T | grep -E "^(permitrootlogin|x11forwarding|maxauthtries) "

echo "== 3. Archivos con contraseñas: solo los puede leer tu usuario"
for f in ~/minecraft-server/server.properties ~/.config/playit_gg/playit.toml \
         ~/viaproxy/plugins/Geyser/key.pem ~/minecraft-server/config/floodgate/key.pem; do [ -f "$f" ] && chmod 600 "$f" || true; done
[ -d ~/.config/playit_gg ] && chmod 700 ~/.config/playit_gg || true
echo "Listo."

echo "== 4. Actualizaciones de seguridad automáticas"
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq unattended-upgrades >/dev/null
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\nAPT::Periodic::AutocleanInterval "7";\n' | \
  sudo tee /etc/apt/apt.conf.d/20auto-upgrades >/dev/null
systemctl is-enabled unattended-upgrades

echo
echo "== 5. Cambia la contraseña de tu usuario $USER (escribe la actual y luego la nueva dos veces)"
passwd
echo
echo "Todo listo. La próxima vez entra con la contraseña nueva."
