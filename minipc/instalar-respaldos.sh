#!/bin/bash
# BlockHost - programa el respaldo automatico todos los dias a las 4:00 am (systemd timer).
set -e
RUTA="$HOME/BlockHost/respaldo.py"
chmod +x "$RUTA"

sudo tee /etc/systemd/system/novamc-respaldo.service >/dev/null <<EOF
[Unit]
Description=BlockHost - respaldo del mundo de Minecraft
After=minecraft.service

[Service]
Type=oneshot
User=$USER
ExecStart=/usr/bin/python3 $RUTA
EOF

sudo tee /etc/systemd/system/novamc-respaldo.timer >/dev/null <<EOF
[Unit]
Description=BlockHost - respaldo diario a las 4:00

[Timer]
OnCalendar=*-*-* 04:00:00
Persistent=true

[Install]
WantedBy=timers.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now novamc-respaldo.timer
echo "=== Haciendo un primer respaldo de prueba ==="
sudo systemctl start novamc-respaldo.service
journalctl -u novamc-respaldo.service -n 8 --no-pager
echo
systemctl list-timers novamc-respaldo.timer --no-pager
ls -lh ~/respaldos/
