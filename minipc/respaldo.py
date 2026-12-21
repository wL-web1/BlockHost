#!/usr/bin/env python3
"""
BlockHost - respaldo automatico del servidor de Minecraft.
- Avisa al servidor por RCON para que guarde todo y pause el guardado mientras copia.
- Comprime la carpeta del servidor (sin logs) en ~/respaldos/.
- Conserva solo los ultimos N respaldos.
- Si hay una memoria USB montada con una carpeta "novamc-respaldos", copia ahi tambien.
Funciona en Linux (tar con baja prioridad) y en Windows (tarfile de Python).
Uso: python3 respaldo.py                 crear un respaldo
     python3 respaldo.py --lista         lista de respaldos en JSON
     python3 respaldo.py --borrar ARCH   borrar un respaldo
     python3 respaldo.py --restaurar ARCH  (Windows) devolver el mundo a ese respaldo
"""
import glob, json, os, re, shutil, socket, struct, subprocess, sys, tarfile, time
from datetime import datetime

HOME = os.path.expanduser("~")
SERVER = os.environ.get("NOVAMC_DIR", os.path.join(HOME, "minecraft-server"))
DESTINO = os.path.join(HOME, "respaldos")
WINDOWS = os.name == "nt"
EXCLUIR = ["logs", "crash-reports", "debug", ".fabric", "libraries", "versions", "cache", ".paper-remapped"]
INTENTOS_MOVER, PAUSA_MOVER_S = 10, 0.5
NOMBRE_OK = re.compile(r"^novamc-\d{4}-\d{2}-\d{2}_\d{4}\.tar\.gz$")


def _conservar():
    """Cuantos respaldos guardar (~/BlockHost/config.json -> respaldos.conservar, 7 si no hay)."""
    try:
        with open(os.path.join(HOME, "BlockHost", "config.json"), encoding="utf-8") as f:
            n = int((json.load(f).get("respaldos") or {}).get("conservar") or 7)
        return max(1, min(n, 60))
    except (OSError, ValueError, TypeError, AttributeError):
        return 7


CONSERVAR = _conservar()


def log(msg):
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


class Rcon:
    def __init__(self, puerto, clave):
        self.s = socket.create_connection(("127.0.0.1", puerto), timeout=10)
        self._enviar(3, clave)
        if self._recibir()[0] == -1:
            raise PermissionError("contraseña de la consola incorrecta")

    def _enviar(self, tipo, texto):
        cuerpo = struct.pack("<ii", 1, tipo) + texto.encode("utf-8") + b"\x00\x00"
        self.s.sendall(struct.pack("<i", len(cuerpo)) + cuerpo)

    def _recibir(self):
        largo = struct.unpack("<i", self._leer(4))[0]
        datos = self._leer(largo)
        pid, _ = struct.unpack("<ii", datos[:8])
        return pid, datos[8:-2].decode("utf-8", "replace")

    def _leer(self, n):
        b = b""
        while len(b) < n:
            parte = self.s.recv(n - len(b))
            if not parte:
                raise ConnectionError("la consola cerró la conexión")
            b += parte
        return b

    def cmd(self, texto):
        self._enviar(2, texto)
        return self._recibir()[1]

    def cerrar(self):
        self.s.close()


def conectar_rcon():
    props = dict(re.findall(r"^([\w.-]+)=(.*)$", open(os.path.join(SERVER, "server.properties"),
                                                       encoding="utf-8").read(), re.M))
    if props.get("enable-rcon") != "true" or not props.get("rcon.password"):
        return None
    try:
        return Rcon(int(props.get("rcon.port", 25575)), props["rcon.password"])
    except Exception as e:
        log(f"La consola no contesta ({e}). Hago el respaldo sin pausar el guardado.")
        return None


def main():
    if not os.path.isdir(SERVER):
        log(f"No encontré la carpeta del servidor: {SERVER}"); sys.exit(1)
    os.makedirs(DESTINO, exist_ok=True)
    archivo = os.path.join(DESTINO, f"novamc-{datetime.now():%Y-%m-%d_%H%M}.tar.gz")

    rcon = conectar_rcon()
    if rcon:
        rcon.cmd("say Respaldo del mundo en curso, puede ir un poco lento...")
        rcon.cmd("save-off")
        log("Minecraft guardó el mundo: " + rcon.cmd("save-all flush").strip())
        time.sleep(3)

    t0 = time.time()
    try:
        if WINDOWS:
            _comprimir_windows(archivo)
        else:
            excl = [f"--exclude=minecraft-server/{e}" for e in EXCLUIR]
            # nice/ionice: baja prioridad para no causar lag
            r = subprocess.run(["nice", "-n", "19", "ionice", "-c3", "tar", "czf", archivo, *excl,
                                "-C", os.path.dirname(SERVER), os.path.basename(SERVER)], capture_output=True, text=True)
            # tar devuelve 1 si un archivo cambio mientras copiaba: el respaldo sigue siendo util
            if r.returncode > 1:
                log("No se pudo comprimir el respaldo: " + r.stderr.strip()[:500])
                if os.path.exists(archivo):
                    os.remove(archivo)
                sys.exit(1)
    finally:
        if rcon:
            try:
                rcon.cmd("save-on")
                rcon.cmd("say Respaldo terminado.")
                rcon.cerrar()
            except OSError as e:   # p.ej. el despertador apago Minecraft mientras se copiaba
                log(f"El servidor se apagó durante el respaldo ({e}).")

    tam = os.path.getsize(archivo) / 1e6
    log(f"Respaldo creado: {archivo} ({tam:.1f} MB en {time.time() - t0:.0f} s)")

    # rotacion: borrar los mas viejos
    todos = sorted(glob.glob(os.path.join(DESTINO, "novamc-*.tar.gz")), key=os.path.getmtime)
    for viejo in todos[:-CONSERVAR]:
        os.remove(viejo)
        log(f"Borré un respaldo viejo: {os.path.basename(viejo)}")

    # copia extra en USB si esta conectada (carpeta novamc-respaldos en la raiz de la memoria)
    usbs = [] if WINDOWS else glob.glob(f"/media/{os.environ.get('USER', '')}/*/novamc-respaldos") + glob.glob("/mnt/*/novamc-respaldos")
    for usb in usbs:
        try:
            shutil.copy2(archivo, usb)
            en_usb = sorted(glob.glob(os.path.join(usb, "novamc-*.tar.gz")), key=os.path.getmtime)
            for viejo in en_usb[:-CONSERVAR]:
                os.remove(viejo)
            log(f"También lo copié a la USB: {usb}")
        except OSError as e:
            log(f"No se pudo copiar a la USB {usb}: {e}")



def _comprimir_windows(archivo):
    """Como tar czf, pero con Python (Windows no siempre trae tar con gzip). Baja prioridad para no dar lag."""
    try:
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass
    raiz = os.path.basename(SERVER)

    def filtro(info):
        partes = info.name.replace("\\", "/").split("/")
        if len(partes) > 1 and partes[1] in EXCLUIR:
            return None
        if partes[-1] == "session.lock":          # Minecraft lo tiene bloqueado mientras corre
            return None
        return info

    parcial = archivo + ".parcial"
    try:
        with tarfile.open(parcial, "w:gz", compresslevel=6) as t:
            for nombre in sorted(os.listdir(SERVER)):
                if nombre in EXCLUIR:
                    continue
                ruta = os.path.join(SERVER, nombre)
                try:
                    t.add(ruta, arcname=raiz + "/" + nombre, filter=filtro)
                except (PermissionError, OSError) as e:       # un archivo en uso: se salta y se sigue
                    log(f"No se pudo copiar {nombre}: {e}")
        os.replace(parcial, archivo)
    except BaseException:
        try:
            os.remove(parcial)
        except OSError:
            pass
        raise


def lista():
    r = []
    for ruta in glob.glob(os.path.join(DESTINO, "novamc-*.tar.gz")):
        n = os.path.basename(ruta)
        if NOMBRE_OK.match(n):
            st = os.stat(ruta)
            r.append({"archivo": n, "mb": round(st.st_size / 1e6, 1), "fecha": int(st.st_mtime)})
    r.sort(key=lambda x: x["fecha"], reverse=True)
    print(json.dumps({"respaldos": r}))


def _ruta_valida(nombre):
    if not (isinstance(nombre, str) and NOMBRE_OK.match(nombre)):
        print("Ese respaldo no es válido. Elige otro de la lista."); sys.exit(2)
    ruta = os.path.join(DESTINO, nombre)
    if not os.path.isfile(ruta):
        print("Ese respaldo ya no está. Elige otro de la lista."); sys.exit(1)
    return ruta


def borrar(nombre):
    os.remove(_ruta_valida(nombre))
    print("Respaldo borrado.")


def _mover(origen, destino):
    """Un antivirus puede tener la carpeta abierta un momento: se prueba varias veces."""
    for intento in range(INTENTOS_MOVER):
        try:
            return os.rename(origen, destino)
        except PermissionError:
            if intento == INTENTOS_MOVER - 1:
                raise
            time.sleep(PAUSA_MOVER_S)


def _cambiar_mundo(nuevo, actual, antes):
    """`nuevo` queda en lugar de `actual`, que se guarda en `antes`. Si falla, `actual` sigue en su sitio."""
    hubo = os.path.isdir(actual)
    if hubo:
        _mover(actual, antes)
    try:
        _mover(nuevo, actual)
    except OSError:
        if hubo:
            _mover(antes, actual)
        raise


def restaurar_windows(nombre):
    """Igual que restaurar.sh: solo cambia la carpeta del mundo; el mundo actual se guarda aparte."""
    ruta = _ruta_valida(nombre)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import winsrv
    props = winsrv._props()
    mundo = (props.get("level-name") or "world").strip() or "world"
    if not re.fullmatch(r"[A-Za-z0-9_\- ]{1,60}", mundo):
        print("El nombre del mundo en server.properties es raro. No se cambió nada."); sys.exit(1)
    tmp = SERVER + "-restaurando"          # en el mismo disco: cambiar el mundo es solo cambiar nombres
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    try:
        _restaurar_desde(ruta, mundo, tmp, winsrv)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"Mundo restaurado desde {nombre}.")


def _restaurar_desde(ruta, mundo, tmp, winsrv):
    raiz = os.path.basename(SERVER)
    print("1/4 Revisando el respaldo...", flush=True)
    prefijo = f"{raiz}/{mundo}/"
    with tarfile.open(ruta, "r:gz") as t:
        miembros = [m for m in t.getmembers() if m.name == prefijo[:-1] or m.name.startswith(prefijo)]
        t.extractall(tmp, members=miembros, filter="data")
    nuevo = os.path.join(tmp, raiz, mundo)
    if not os.path.isfile(os.path.join(nuevo, "level.dat")):
        print("El respaldo no tiene un mundo. No se cambió nada."); sys.exit(1)
    estaba = bool(winsrv.proceso())
    print("2/4 Apagando el servidor...", flush=True)
    if not winsrv.detener():
        print("No se pudo apagar el servidor. No se cambió nada."); sys.exit(1)
    fecha = datetime.now().strftime("%Y%m%d-%H%M%S")
    actual = os.path.join(SERVER, mundo)
    print(f"3/4 Cambiando el mundo (el actual se guarda como {mundo}-antes-de-restaurar-{fecha})...", flush=True)
    try:
        _cambiar_mundo(nuevo, actual, f"{actual}-antes-de-restaurar-{fecha}")
    except OSError as e:
        print(f"No se pudo cambiar el mundo. Quedó el de antes. ({e})"); sys.exit(1)
    finally:
        if estaba:
            print("4/4 Prendiendo el servidor...", flush=True)
            winsrv.prender()


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):        # con LANG=C los acentos romperian la salida
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:]
    if args[:1] == ["--lista"]:
        lista()
    elif args[:1] == ["--borrar"] and len(args) == 2:
        borrar(args[1])
    elif args[:1] == ["--restaurar"] and len(args) == 2 and WINDOWS:
        restaurar_windows(args[1])
    elif not args:
        main()
    else:
        log("Uso: respaldo.py [--lista | --borrar ARCHIVO | --restaurar ARCHIVO]"); sys.exit(2)
