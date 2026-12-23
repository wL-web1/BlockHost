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
# no chmod: un mod puede dejar en la carpeta del servidor un enlace a otro archivo, y chmod lo sigue
python3 ~/BlockHost/enlaces.py privado >/dev/null && echo "Listo." || echo "Hay un enlace donde debería haber un archivo con contraseñas. No se tocó."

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
