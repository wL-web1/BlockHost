#!/bin/bash
# BlockHost - Optimizacion de Linux Mint para que el sistema use <=10% de RAM/CPU
set -e
echo "=== ANTES ==="; free -h
ps -eo rss,comm | grep -v java | awk 'NR>1{s+=$1} END{printf "Sistema (sin Minecraft): %.0f MB\n", s/1024}'

# 1. Sin escritorio grafico (el mayor ahorro: 0.8-1.5 GB)
sudo systemctl set-default multi-user.target

# 2. Apagar servicios que un servidor no necesita
for s in cups cups-browsed bluetooth avahi-daemon ModemManager \
         colord kerneloops switcheroo-control whoopsie apport; do
  sudo systemctl disable --now "$s" 2>/dev/null && echo "apagado: $s" || true
done

# 3. Limitar los logs del sistema
sudo mkdir -p /etc/systemd/journald.conf.d
printf "[Journal]\nSystemMaxUse=50M\nRuntimeMaxUse=20M\n" | \
  sudo tee /etc/systemd/journald.conf.d/limite.conf >/dev/null
sudo journalctl --vacuum-size=50M

# 4. Swap solo como ultimo recurso, comprimida en RAM (zram)
echo "vm.swappiness=10" | sudo tee /etc/sysctl.d/99-servidor.conf >/dev/null
sudo sysctl --system >/dev/null
sudo apt install -y zram-tools
printf "ALGO=zstd\nPERCENT=25\n" | sudo tee /etc/default/zramswap >/dev/null
sudo systemctl restart zramswap || true

# 5. Prioridad de CPU y disco para Minecraft y Playit
for svc in minecraft playit; do
  sudo mkdir -p /etc/systemd/system/$svc.service.d
  printf "[Service]\nCPUWeight=1000\nIOWeight=1000\nNice=-5\n" | \
    sudo tee /etc/systemd/system/$svc.service.d/prioridad.conf >/dev/null
done
sudo systemctl daemon-reload

echo "Listo. Reinicia con: sudo reboot"
