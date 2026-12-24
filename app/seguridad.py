"""Revision de seguridad de la PC del servidor y sus arreglos."""
import os
import re

from crear import estado_instalacion
from nucleo import DATOS, anotar
from pareo import PCsConAcceso
from permisos import DUENO
from sesiones import SESION, _winsrv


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
               "sh -c 'mkdir -p /etc/systemd/system/{SERVICIO}.service.d && printf \"[Unit]\\nStartLimitIntervalSec=300\\nStartLimitBurst=4\\n"
               "\\n[Service]\\nRestart=on-failure\\nRestartSec=15\\nSuccessExitStatus=\\nSuccessExitStatus=143\\n\" > /etc/systemd/system/{SERVICIO}.service.d/blockhost-caidas.conf"
               " && systemctl daemon-reload'", True),
    "rcon_local": ("Consola interna solo desde la PC del servidor",
                   "python3 {CASA}/BlockHost/rcon_local.py --proteger {CASA}/{SRV} {SERVICIO}", True),
    "claves": ("Tus contraseñas, lejos de los mods", "python3 {CASA}/BlockHost/privado.py --proteger {CASA} {SRV} {SERVICIO}", True),
    # sin chmod: un mod puede dejar en la carpeta del servidor un enlace a otro archivo, y chmod lo sigue
    "permisos": ("Proteger archivos con contraseñas", "python3 ~/BlockHost/enlaces.py privado", False),
}


# lo que ofrece el boton de cada punto: una accion, o la pantalla donde se arregla
SOLUCIONES = {
    "whitelist": {"texto": "Activar", "accion": {"tipo": "arreglar", "id": "whitelist"}, "aviso": "Solo entrarán los que estén en la lista blanca."},
    "online_mode": {"texto": "Arreglar", "accion": {"tipo": "ajustes_servidor", "cambios": {"online-mode": "true"}}, "reinicio": True,
                    "aviso": "Quien use una cuenta sin comprar ya no podrá entrar, y los demás podrían empezar sin sus cosas."},
    "operadores": {"texto": "Ver jugadores", "ir": "jugadores/roles"},
    "respaldos": {"texto": "Hacer un respaldo", "accion": {"tipo": "respaldo_ahora"}},
    "respaldo_usb": {"texto": "Ver respaldos", "ir": "deshacer"},
    "otras_pcs": {"texto": "Ver PCs", "ir": "ayudantes"},
}


def _con_solucion(p):
    clave = p.get("arreglo")
    return {**p, "arreglo": SOLUCIONES.get(clave) or {"texto": "Arreglar", "accion": {"tipo": "arreglar", "id": clave}} if clave else None}


def _otras_pcs():
    """Las otras PCs que pueden hacer todo en este servidor (solo se sabe en la PC del servidor)."""
    duenos = [p["nombre"] or "?" for p in PCsConAcceso(os.path.join(DATOS, "agente-pcs.json")).lista() if p["id"] != "local" and p["permiso"] == DUENO]
    return {"id": "otras_pcs", "ok": None if duenos else True, "titulo": "Otras PCs con todos los permisos", "arreglo": "otras_pcs",
            "detalle": f"Pueden hacer todo: {', '.join(duenos)}." if duenos else "Solo esta PC puede hacer todo."}


# como quedo Minecraft la ultima vez que prendio (minipc/encierro.py)
ENCIERRO = {"si": (True, "Minecraft y sus mods no pueden leer tus archivos ni las llaves de BlockDeck."),
            "falta": (None, "Falta reiniciar: después, Minecraft y sus mods ya no podrán leer tus archivos."),
            "no": (False, "Está apagado: un mod malo podría leer tus archivos."),
            "caida": (None, "Minecraft está encerrado, pero se cerró antes de terminar de prender. Si no es por un mod, apaga Encerrar Minecraft en Ajustes."),
            "fallo": (False, "Tu servidor no prendió encerrado, y ahora un mod malo podría leer tus archivos.")}


def _encierro(w):
    import encierro
    ok, detalle = ENCIERRO[encierro.estado(w)]
    return {"id": "encierro", "ok": ok, "titulo": "Tus archivos, lejos de los mods", "detalle": detalle, **({"arreglo": "encierro"} if ok is False else {})}


def _puntos_windows():
    w = _winsrv()
    prendido, cerrada = w.firewall_encendido(), w.consola_cerrada()
    return [{"id": "firewall", "ok": prendido, "titulo": "Firewall de Windows", "arreglo": "firewall_prender",
             "detalle": "Bloquea a los desconocidos." if prendido else "No se pudo leer." if prendido is None else "Está apagado y no bloquea a nadie."},
            {"id": "rcon_local", "ok": cerrada, "titulo": "Consola interna solo desde esta PC", "arreglo": "consola_windows",
             "detalle": "Nadie de la red puede usar la consola de Minecraft." if cerrada else "Otra PC de la red podría intentar entrar a la consola de Minecraft."},
            _encierro(w)]


def arreglar_windows(clave):
    w = _winsrv()
    {"firewall_prender": w.prender_firewall, "consola_windows": w.cerrar_consola, "encierro": lambda: w.guardar_opciones({"encerrado": True})}[clave]()
    anotar(f"seguridad: {clave} arreglado")
    return 0, "Listo. Se aplica la próxima vez que prendas el servidor." if clave == "encierro" else "Listo, quedó arreglado."


def seguridad_completa():
    lista = SESION.json_remoto("--seguridad") + (_puntos_windows() if SESION.modo == "windows" else _puntos_linux())
    if SESION.modo in ("windows", "local"):
        lista.append(_otras_pcs())
    return [_con_solucion(p) for p in lista]


# las carpetas que Minecraft tiene tapadas (minipc/privado.py), y si prendio antes de que se taparan
VER_TAPADAS = ("systemctl show {S} -p FragmentPath -p PrivateUsers -p InaccessiblePaths -p TemporaryFileSystem 2>/dev/null; "
               "p=$(systemctl show {S} -p MainPID --value 2>/dev/null); f=/etc/systemd/system/{S}.service.d/blockhost-privado.conf; "
               "if [ \"${p:-0}\" -gt 0 ] && [ -f $f ]; then s=$(ps -o etimes= -p $p); "
               "[ $(($(date +%s) - ${s:-0})) -lt $(stat -c %Y $f) ] && echo FALTA_REINICIAR; fi; true")


def _claves():
    _, out, _ = SESION.ejecutar(VER_TAPADAS.replace("{S}", SESION.servicio))
    p = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
    if not p.get("FragmentPath"):          # todavia no hay servidor
        return []
    comun = f"/home/{SESION.usuario}/BlockHost"
    tapadas = {r.strip('"').lstrip("-").split(":")[0] for r in (p.get("InaccessiblePaths", "") + " " + p.get("TemporaryFileSystem", "")).split()}
    ok = p.get("PrivateUsers") == "yes" and comun in tapadas
    if ok and "FALTA_REINICIAR" in out:
        ok, detalle = None, "Falta reiniciar: después, los mods ya no podrán leer las contraseñas de tu nube ni de tus avisos."
    else:
        detalle = "Los mods no pueden leer las contraseñas de tu nube ni de tus avisos." if ok else "Un mod malo podría leer las contraseñas de tu nube y de tus avisos."
    return [{"id": "claves", "ok": ok, "titulo": "Tus contraseñas, lejos de los mods", "detalle": detalle, **({"arreglo": "claves"} if ok is False else {})}]


def _puntos_linux():
    lista = _claves()
    codigo, ufw, _ = SESION.root("ufw status")
    if codigo == 0:
        activo = "Status: active" in ufw or "Estado: activo" in ufw
        abierto = bool(re.search(r"^22/tcp\s+ALLOW( IN)?\s+(Anywhere|En cualquier)", ufw, re.M))
        lista.append({"id": "firewall", "ok": activo, "titulo": "Puertos cerrados a desconocidos",
                         "detalle": "El cortafuegos de Linux bloquea todo lo que no hace falta." if activo else "El cortafuegos de Linux está apagado y no bloquea a nadie."})
        lista.append({"id": "ssh_lan", "ok": not abierto, "titulo": "Entrada a distancia solo desde tu casa",
                         "detalle": "Solo se puede entrar desde tu red." if not abierto
                         else "Alguien de fuera podría intentar entrar a la PC del servidor.", "arreglo": "ssh_lan"})
    _, out, _ = SESION.ejecutar(f"systemctl show {SESION.servicio} -p Restart -p StartLimitBurst -p StartLimitIntervalUSec -p SuccessExitStatus 2>/dev/null")
    p = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
    if p.get("Restart"):
        m = re.match(r"(?:(\d+)min)?\s*(?:(\d+)s)?", p.get("StartLimitIntervalUSec", ""))
        intervalo = (int(m.group(1) or 0) * 60 + int(m.group(2) or 0)) if m else 0
        burst = int(p.get("StartLimitBurst") or 0)
        ok = p["Restart"] in ("on-failure", "always", "on-abnormal") and 0 < burst <= 5 and intervalo >= 120 \
            and "1" not in p.get("SuccessExitStatus", "").split()          # hasta la 1.6.0, una caida con codigo 1 contaba como apagado normal
        lista.append({"id": "caidas", "ok": ok, "titulo": "Reinicio automático con freno",
                      "detalle": "Si el servidor se cae, vuelve a prender solo. Si se cae muchas veces seguidas, se queda apagado y te avisa." if ok
                      else "Si el servidor se cae, podría quedarse apagado, o caerse una y otra vez.", "arreglo": "caidas"})
    _, out, _ = SESION.ejecutar(f"systemctl show {SESION.servicio} -p DropInPaths --value 2>/dev/null; "
                                f"grep -h '^rcon.ip=127.0.0.1' {SESION.sh(SESION.en_servidor('server.properties'))}")
    cerrada = "blockhost-rcon.conf" in out or (
        "rcon.ip=127.0.0.1" in out and (estado_instalacion()["servidor"] or {}).get("tipo") in ("paper", "purpur"))
    lista.append({"id": "rcon_local", "ok": cerrada, "titulo": "Consola interna solo desde esta PC",
                  "detalle": "Nadie de la red puede usar la consola de Minecraft." if cerrada
                  else "Otra PC de la red podría intentar entrar a la consola de Minecraft.", "arreglo": "rcon_local"})
    codigo, sshd, _ = SESION.root("sshd -T")
    if codigo == 0:
        pw = "passwordauthentication yes" in sshd
        lista.append({"id": "ssh_pw", "ok": True if not pw else None, "titulo": "Contraseña de la PC del servidor",
                      "detalle": "Usa una larga que no uses en otro sitio. Puedes cambiarla abajo." if pw
                      else "Solo se entra con una llave, sin contraseña."})
    return lista
