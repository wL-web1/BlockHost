"""Revision de seguridad de la PC del servidor y sus arreglos."""
import re

from crear import estado_instalacion
from red import red_casa
from sesiones import SESION


ARREGLOS = {
    "ssh_lan": ("SSH solo desde la red de casa",
                "sh -c 'ufw allow from {RED} to any port 22 proto tcp comment \"SSH LAN\" >/dev/null"
                " && (ufw delete allow 22/tcp >/dev/null 2>&1; true)'", True),
    "ssh_ajustes": ("Ajustes seguros de SSH",
                    "sh -c 'printf \"PermitRootLogin no\\nX11Forwarding no\\nMaxAuthTries 3\\nLoginGraceTime 30\\n\""
                    " > /etc/ssh/sshd_config.d/10-novamc.conf && sshd -t && systemctl reload ssh'", True),
    "auto_updates": ("Actualizaciones automáticas",
                     "sh -c 'DEBIAN_FRONTEND=noninteractive apt-get install -y -qq unattended-upgrades >/dev/null"
                     " && printf \"APT::Periodic::Update-Package-Lists \\\"1\\\";\\nAPT::Periodic::Unattended-Upgrade"
                     " \\\"1\\\";\\nAPT::Periodic::AutocleanInterval \\\"7\\\";\\n\" > /etc/apt/apt.conf.d/20auto-upgrades'", True),
    "caidas": ("Reinicio automático con freno",
               "sh -c 'mkdir -p /etc/systemd/system/minecraft.service.d && printf \"[Unit]\\nStartLimitIntervalSec=300\\nStartLimitBurst=4\\n"
               "\\n[Service]\\nRestart=on-failure\\nRestartSec=15\\n\" > /etc/systemd/system/minecraft.service.d/blockhost-caidas.conf"
               " && systemctl daemon-reload'", True),
    "rcon_local": ("Consola interna solo desde la PC del servidor",
                   "python3 {CASA}/BlockHost/rcon_local.py --proteger {CASA}/minecraft-server", True),
    "permisos": ("Proteger archivos con contraseñas",
                 "cd ~ && chmod 600 minecraft-server/server.properties .config/playit_gg/playit.toml"
                 " viaproxy/plugins/Geyser/key.pem minecraft-server/config/floodgate/key.pem 2>/dev/null;"
                 " chmod 700 .config/playit_gg 2>/dev/null; true", False),
}


def seguridad_completa():
    lista = SESION.json_remoto("--seguridad")
    codigo, ufw, _ = SESION.root("ufw status")
    if codigo == 0:
        activo = "Status: active" in ufw or "Estado: activo" in ufw
        abierto = bool(re.search(r"^22/tcp\s+ALLOW( IN)?\s+(Anywhere|En cualquier)", ufw, re.M))
        lista.insert(0, {"id": "firewall", "ok": activo, "titulo": "Puertos cerrados a desconocidos",
                         "detalle": "El cortafuegos de Linux bloquea todo lo que no hace falta." if activo else "El cortafuegos de Linux está apagado y no bloquea a nadie."})
        lista.insert(1, {"id": "ssh_lan", "ok": not abierto, "titulo": "SSH solo desde tu casa",
                         "detalle": f"Solo se puede entrar desde la red {red_casa() or 'de casa'}." if not abierto
                         else "Se puede intentar entrar por SSH desde cualquier lugar.", "arreglo": "ssh_lan"})
    _, out, _ = SESION.ejecutar("systemctl show minecraft -p Restart -p StartLimitBurst -p StartLimitIntervalUSec 2>/dev/null")
    p = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
    if p.get("Restart"):
        m = re.match(r"(?:(\d+)min)?\s*(?:(\d+)s)?", p.get("StartLimitIntervalUSec", ""))
        intervalo = (int(m.group(1) or 0) * 60 + int(m.group(2) or 0)) if m else 0
        burst = int(p.get("StartLimitBurst") or 0)
        ok = p["Restart"] in ("on-failure", "always", "on-abnormal") and 0 < burst <= 5 and intervalo >= 120
        lista.append({"id": "caidas", "ok": ok, "titulo": "Reinicio automático con freno",
                      "detalle": "Si el servidor se cae, vuelve a prender solo. Si se cae muchas veces seguidas, se queda apagado y te avisa." if ok
                      else "Si el servidor se cae, podría quedarse apagado, o caerse una y otra vez.", "arreglo": "caidas"})
    _, out, _ = SESION.ejecutar("systemctl show minecraft -p DropInPaths --value 2>/dev/null; grep -h '^rcon.ip=127.0.0.1' ~/minecraft-server/server.properties")
    cerrada = "blockhost-rcon.conf" in out or (
        "rcon.ip=127.0.0.1" in out and (estado_instalacion()["servidor"] or {}).get("tipo") in ("paper", "purpur"))
    lista.append({"id": "rcon_local", "ok": cerrada, "titulo": "Consola interna solo desde esta PC",
                  "detalle": "Nadie de la red puede usar la consola de Minecraft." if cerrada
                  else "Otra PC de la red podría intentar entrar a la consola de Minecraft.", "arreglo": "rcon_local"})
    codigo, sshd, _ = SESION.root("sshd -T")
    if codigo == 0:
        pw = "passwordauthentication yes" in sshd
        lista.append({"id": "ssh_pw", "ok": True if not pw else None, "titulo": "Entrada por contraseña",
                      "detalle": "SSH acepta contraseña: usa una larga y única. Puedes cambiarla abajo." if pw
                      else "Solo se entra con llave SSH."})
    return lista
