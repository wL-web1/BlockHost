#!/bin/bash
# BlockHost - programa el respaldo automatico todos los dias a las 4:00 am (systemd timer).
set -e
sudo python3 "$HOME/BlockHost/respaldo_diario.py" poner "$USER" 04:00
echo "=== Haciendo el primer respaldo ==="
sudo systemctl start novamc-respaldo.service
journalctl -u novamc-respaldo.service -n 8 --no-pager
echo
systemctl list-timers novamc-respaldo.timer --no-pager
ls -lh ~/respaldos/
