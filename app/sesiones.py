"""Donde corren los comandos: otra PC por SSH, esta PC (Linux o Windows) o el agente de la PC del servidor.

Todo el codigo usa SESION.algo; `SESION.usar(...)` cambia la sesion en uso.
"""
import base64
import hashlib
import hmac
import http.client
import json
import os
import re
import shlex
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.parse
from datetime import datetime

import paramiko

import pareo
import permisos
import perfil          # de minipc/: nucleo pone esa carpeta en la ruta
import progreso
from hijos import entorno_hijo
from lugar import EN_USO, Lugar
from nucleo import (
    ARCHIVOS_REMOTOS, CONFIG, DATOS, KNOWN_HOSTS, MAC_OK, MINIPC, NO_WIN, REMOTO, USUARIO_LOCAL, anotar, poner_config,
)


class HuellaNueva(Exception):
    def __init__(self, huella):
        self.huella = huella


class Politica(paramiko.MissingHostKeyPolicy):
    """Equipo desconocido: solo se acepta si el usuario confirmo esa huella exacta."""
    def __init__(self, aceptada):
        self.aceptada = aceptada

    def missing_host_key(self, client, hostname, key):
        huella = "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
        if not self.aceptada or not hmac.compare_digest(self.aceptada, huella):
            raise HuellaNueva(huella)
        client.get_host_keys().add(hostname, key.get_name(), key)
        os.makedirs(os.path.dirname(KNOWN_HOSTS), exist_ok=True)
        with open(KNOWN_HOSTS, "a", encoding="utf-8") as f:
            f.write(f"{hostname} {key.get_name()} {key.get_base64()}\n")


class _Comun(Lugar):
    """Lo que hacen igual la sesion remota (SSH) y la local: todo pasa por ejecutar()."""
    modo = None

    def root(self, comando, extra="", timeout=60):
        """sudo -k obliga a pedir la contrasena siempre (asi stdin es predecible)."""
        return self.ejecutar(f"sudo -k -S -p '' {comando}", entrada=self._pw + "\n" + extra, timeout=timeout)

    def json_remoto(self, args):
        codigo, out, err = self.ejecutar(f"{REMOTO} {args}")
        try:
            return json.loads(out)
        except ValueError:
            raise RuntimeError((err or out or f"No se pudo hacer (código {codigo}).").strip()[:300])

    def sincronizar(self):
        """Copia a ~/BlockHost de la PC del servidor la version actual de los scripts si cambiaron."""
        _, out, _ = self.ejecutar("if [ -d ~/NovaMC ] && [ ! -L ~/NovaMC ] && [ ! -e ~/BlockHost ]; then mv ~/NovaMC ~/BlockHost && ln -s BlockHost ~/NovaMC; fi; "
                                  "mkdir -p ~/BlockHost && cd ~/BlockHost && sha256sum " + " ".join(ARCHIVOS_REMOTOS) + " 2>/dev/null")
        remotos = {l.split()[1].lstrip("*"): l.split()[0] for l in out.splitlines() if len(l.split()) == 2}
        subidos = []
        for nombre in ARCHIVOS_REMOTOS:
            local = os.path.join(MINIPC, nombre)
            if not os.path.exists(local):
                continue
            with open(local, "rb") as f:
                datos = f.read().replace(b"\r\n", b"\n")
            if hashlib.sha256(datos).hexdigest() != remotos.get(nombre):
                self.escribir_bytes(f"BlockHost/{nombre}", datos, 0o755)
                subidos.append(nombre)
        if subidos:
            anotar(f"sincronizado en la PC del servidor: {', '.join(subidos)}")
        return subidos

    def guardar_macs(self):
        """Anota las direcciones MAC de la PC del servidor para poder prenderla con Wake-on-LAN."""
        _, out, _ = self.ejecutar("for i in /sys/class/net/*; do n=${i##*/}; [ \"$n\" = lo ] || "
                                  "echo \"$n $(cat $i/address) $(cat $i/operstate)\"; done")
        macs = []
        for l in out.splitlines():
            p = l.split()
            if len(p) == 3 and MAC_OK.match(p[1]) and p[1] != "00:00:00:00:00:00":
                macs.append({"interfaz": p[0], "mac": p[1], "activa": p[2] == "up",
                             "wifi": p[0].startswith(("wl", "wlan"))})
        if macs:
            poner_config(macs=macs, macs_de=CONFIG.get("host"))      # de que servidor son (para "Como entrar")

    def cambiar_pw(self, nueva):
        self._pw = nueva


LATIDO_S = 15          # cada cuanto se avisa que seguimos ahi: sin eso, una conexion muerta no se nota hasta mucho despues
ABRIR_S = 15
ESPERA_SFTP_S = 60          # sin recibir nada en ese tiempo, la copia se da por cortada
A_LA_VEZ = 6          # sshd deja 10 por conexion
CORTADA = "La PC del servidor no contestó. Prueba otra vez."
MAL_COPIADO = "La copia no llegó completa. Prueba otra vez."


def _leer_errores(canal, trozos):
    """Va en su hilo: si nadie lee los errores mientras llega la salida, un comando que dice muchos se queda parado."""
    while True:
        try:
            trozo = canal.recv_stderr(1 << 16)
        except socket.timeout:
            if canal.closed:
                return
            continue
        except (OSError, EOFError, paramiko.SSHException):
            return
        if not trozo:
            return
        trozos.append(trozo)


class Sesion(_Comun):
    """Modo remoto: la app corre en otra computadora y entra por SSH.
    Cada comando va por su canal de la misma conexion: uno largo no deja esperando a los demas. `lock` es solo para entrar."""
    modo = "remoto"

    def __init__(self):
        self.cli = None
        self.host = self.usuario = self._pw = None
        self.lock = threading.Lock()
        self._sitio = threading.BoundedSemaphore(A_LA_VEZ)

    @property
    def conectado(self):
        cli = self.cli          # otro hilo puede quitarla entre una pregunta y la siguiente
        transporte = cli.get_transport() if cli is not None else None
        return transporte is not None and transporte.is_active()

    def conectar(self, host, usuario, pw, huella=None):
        cli = paramiko.SSHClient()
        if os.path.exists(KNOWN_HOSTS):
            cli.load_host_keys(KNOWN_HOSTS)
        cli.set_missing_host_key_policy(Politica(huella))
        cli.connect(host, username=usuario, password=pw, timeout=10, banner_timeout=15, auth_timeout=20, look_for_keys=False, allow_agent=False)
        cli.get_transport().set_keepalive(LATIDO_S)
        self.cerrar()
        self.cli, self.host, self.usuario, self._pw = cli, host, usuario, pw

    def cerrar(self):
        if self.cli:
            try:
                self.cli.close()
            except Exception:
                pass
        self.cli, self._pw = None, None

    def ejecutar(self, comando, entrada=None, timeout=60):
        if not self._pw:
            raise PermissionError("La sesión se cerró. Vuelve a entrar.")
        with self._sitio:
            comando = self._con_servidor(comando)
            cli, canal = self._lanzar(lambda c: c.exec_command(comando), timeout)
            # desde aqui el comando ya corre alla: si se corta no se repite (restaurar o instalar dos veces a la vez)
            errores = []
            lector = threading.Thread(target=_leer_errores, args=(canal, errores), daemon=True)
            lector.start()
            try:
                if entrada is not None:
                    canal.sendall(entrada.encode("utf-8") if isinstance(entrada, str) else entrada)
                canal.shutdown_write()
                trozos = iter(lambda: canal.recv(1 << 16), b"")
                salida = progreso.separar(trozos) if progreso.en_trabajo() else b"".join(trozos)
                if not canal.status_event.wait(timeout):
                    raise socket.timeout()
                codigo = canal.recv_exit_status()
                if codigo == -1 and not cli.get_transport().is_active():
                    raise ConnectionError(CORTADA)
                lector.join(timeout)
                return codigo, salida.decode("utf-8", "replace"), b"".join(errores).decode("utf-8", "replace")
            except socket.timeout:
                self._olvidar(cli)
                raise TimeoutError(f"Tardó más de {timeout} segundos y se canceló. Prueba otra vez.") from None
            except (paramiko.SSHException, OSError, EOFError):
                self._olvidar(cli)
                raise
            finally:
                canal.close()

    def _olvidar(self, cli):
        """El siguiente comando entra otra vez. No se cierra: otros pueden seguir usandola, y se cierra sola con el ultimo."""
        with self.lock:
            if self.cli is cli:
                self.cli = None

    def _conexion(self):
        with self.lock:
            if not self.conectado:
                self.conectar(self.host, self.usuario, self._pw)
            return self.cli

    def _lanzar(self, pedir, timeout):
        """Abre un canal y pide algo en el; si la conexion estaba muerta, entra otra vez. -> (la conexion, el canal)"""
        for intento in range(2):
            cli = None
            try:
                cli = self._conexion()
                canal = cli.get_transport().open_session(timeout=ABRIR_S)
                canal.settimeout(timeout)
                pedir(canal)
                return cli, canal
            except (paramiko.SSHException, OSError, EOFError):
                if cli is not None:
                    self._olvidar(cli)
                if intento:
                    raise

    def _con_sftp(self, hacer):
        """Abre SFTP, ejecuta hacer(sftp, casa) y lo cierra. Las rutas relativas son desde la carpeta personal."""
        if not self._pw:
            raise PermissionError("La sesión se cerró. Vuelve a entrar.")
        with self._sitio:
            cli, canal = self._lanzar(lambda c: c.invoke_subsystem("sftp"), ESPERA_SFTP_S)
            try:
                sftp = paramiko.SFTPClient(canal)
                return hacer(sftp, sftp.normalize("."))
            except socket.timeout:
                self._olvidar(cli)
                raise TimeoutError(CORTADA) from None
            finally:
                canal.close()

    @staticmethod
    def _ruta(casa, ruta):
        return ruta if ruta.startswith("/") else f"{casa}/{ruta}"

    def bajar(self, ruta, destino_local):
        self._con_sftp(lambda s, casa: s.get(self._ruta(casa, ruta), destino_local,
                                             callback=lambda van, total: progreso.paso("bajar", van * 100 // total if total else None)))
        codigo, out, _ = self.ejecutar(f"sha256sum < {self.sh(ruta)}", timeout=1800)
        if codigo or out.split()[:1] != [progreso.huella(destino_local)]:
            raise RuntimeError(MAL_COPIADO)

    def subir(self, origen_local, ruta):
        """Como escribir_bytes, sin tener el archivo entero en la memoria."""
        self._con_sftp(lambda s, casa: s.put(origen_local, self._ruta(casa, ruta)))

    def leer_bytes(self, ruta):
        def leer(s, casa):
            with s.file(self._ruta(casa, ruta), "rb") as f:
                return f.read()
        return self._con_sftp(leer)

    def escribir_bytes(self, ruta, datos, modo=None):
        def escribir(s, casa):
            destino = self._ruta(casa, ruta)
            with s.file(destino + ".nuevo", "wb") as f:
                f.write(datos)
            if modo is not None:
                s.chmod(destino + ".nuevo", modo)
            s.posix_rename(destino + ".nuevo", destino)          # de golpe: si se corta a la mitad, sigue el de antes
        self._con_sftp(escribir)


class SesionLocal(_Comun):
    """Modo local: la app corre EN la PC Linux del servidor. Sin SSH: bash -c y sudo con la contrasena."""
    modo = "local"
    casa_servidor = property(Lugar._casa_en_esta_pc)

    def __init__(self):
        self.cli = None
        self.host, self.usuario, self._pw = "127.0.0.1", USUARIO_LOCAL, None
        self.casa = os.path.expanduser("~")
        self.lock = threading.Lock()

    @property
    def conectado(self):
        return self._pw is not None

    def conectar(self, pw):
        """Comprueba la contrasena de Linux del usuario actual con sudo."""
        try:
            r = subprocess.run(["sudo", "-k", "-S", "-p", "", "true"], input=(pw + "\n").encode("utf-8"),
                               capture_output=True, timeout=30, cwd=self.casa, env=entorno_hijo())
        except FileNotFoundError:
            raise PermissionError("A esta PC le falta sudo. Instálalo y prueba otra vez.")
        if r.returncode:
            if b"sudoers" in r.stderr:
                raise PermissionError(f"El usuario {self.usuario} no tiene permiso de administrador (sudo). Entra con otro.")
            raise PermissionError("La contraseña no es correcta.")
        self._pw = pw

    def cerrar(self):
        self._pw = None

    def ejecutar(self, comando, entrada=None, timeout=60):
        if not self._pw:
            raise PermissionError("La sesión se cerró. Vuelve a entrar.")
        try:
            codigo, salida, errores = progreso.correr(["bash", "-c", self._con_servidor(comando)], (entrada or "").encode("utf-8"), timeout,
                                                      cwd=self.casa, env=entorno_hijo())
        except subprocess.TimeoutExpired:
            raise TimeoutError(f"Tardó más de {timeout} segundos y se canceló. Prueba otra vez.")
        return codigo, salida.decode("utf-8", "replace"), errores.decode("utf-8", "replace")

    def _ruta(self, ruta):
        return ruta if os.path.isabs(ruta) else os.path.join(self.casa, ruta)

    def bajar(self, ruta, destino_local):
        progreso.copiar_ruta(self._ruta(ruta), destino_local)

    def leer_bytes(self, ruta):
        with open(self._ruta(ruta), "rb") as f:
            return f.read()

    def escribir_bytes(self, ruta, datos, modo=None):
        destino = self._ruta(ruta)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino + ".nuevo", "wb") as f:
            f.write(datos)
            f.flush()
            os.fsync(f.fileno())              # si se va la luz justo despues, no queda vacio
        if modo is not None:
            os.chmod(destino + ".nuevo", modo)
        os.replace(destino + ".nuevo", destino)


def script_cmd(nombre, *args):
    """Comando para correr un script de minipc/ en esta PC (en el .exe: BlockDeck.exe --script nombre)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--script", nombre, *args]
    return [sys.executable, os.path.join(MINIPC, nombre), *args]


def _winsrv():
    """Modulos de minipc/ que manejan el servidor en Windows (prender, apagar, RCON, informes)."""
    if MINIPC not in sys.path:
        sys.path.insert(0, MINIPC)
    import winsrv
    import novamc
    if SESION.modo == "windows" and winsrv.PERFIL.id != SESION.id_servidor:
        winsrv.usar(perfil.actual(ident=SESION.id_servidor))
    novamc.CONFIG["server_dir"], novamc.PERFIL = winsrv.DIR, winsrv.PERFIL
    novamc.CONFIG["respaldos"] = [winsrv.PERFIL.respaldos, winsrv.PERFIL.casa]
    novamc.CONFIG["puerto_java"] = winsrv._puerto_juego()      # si no es 25565, Inicio decia que no estaba en linea
    return winsrv


AGENTE_LOCAL_F = os.path.join(DATOS, "agente-local.json")


def _agente_local():
    """Datos para hablar con el agente de esta PC ({"puerto","huella","credencial"}) si esta vivo; si no, None."""
    try:
        with open(AGENTE_LOCAL_F, encoding="utf-8") as f:
            d = json.load(f)
        if not (isinstance(d, dict) and isinstance(d.get("puerto"), int) and d.get("huella") and d.get("credencial")):
            return None
        socket.create_connection(("127.0.0.1", d["puerto"]), timeout=1).close()
        return d
    except (OSError, ValueError):
        return None


HUELLA_OK = re.compile(r"^[0-9a-f]{64}$")


def _huella_normal(h):
    """Huella guardada en hex (sha256 del certificado) o None si no es valida."""
    h = str(h or "").replace(":", "").lower()
    return h if HUELLA_OK.match(h) else None


def _misma_huella(vista, guardada):
    return guardada is not None and hmac.compare_digest(vista.encode("ascii"), guardada.encode("ascii"))


def _tls_agente(ip, puerto, timeout=10):
    """Conexion TLS con un agente (certificado propio: no se valida la cadena, se devuelve su huella para
    compararla a mano ANTES de mandar nada). -> (conexion abierta, huella hex). Errores de red: OSError."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    con = http.client.HTTPSConnection(ip, puerto, context=ctx, timeout=timeout)
    try:
        con.connect()
        return con, hashlib.sha256(con.sock.getpeercert(binary_form=True)).hexdigest()
    except BaseException:
        con.close()
        raise


class SesionWindows(_Comun):
    """Modo Windows: el servidor corre en esta PC como un proceso de Java. No hay bash ni sudo:
    los scripts de BlockDeck se corren directo; lo demas se hace con winsrv.py y pc_windows.py (ver prueba_paridad.py)."""
    modo = "windows"
    casa_servidor = property(Lugar._casa_en_esta_pc)

    def __init__(self):
        self.cli = None
        self.host, self.usuario, self._pw = "127.0.0.1", USUARIO_LOCAL, ""
        self.casa = os.path.expanduser("~")
        self.lock = threading.Lock()

    @property
    def conectado(self):
        return self._pw is not None

    def conectar(self, pw=None):
        self._pw = ""

    def cerrar(self):
        self._pw = None

    def sincronizar(self):
        return []           # los scripts se usan directo desde minipc/

    def guardar_macs(self):
        pass

    def ejecutar(self, comando, entrada=None, timeout=60):
        if self._pw is None:
            raise PermissionError("La sesión se cerró. Vuelve a entrar.")
        m = re.match(r"^python3 ~/BlockHost/([A-Za-z0-9_]+\.py)((?:\s.*)?)$", comando.strip(), re.S)
        if not m or not os.path.isfile(os.path.join(MINIPC, m.group(1))):
            return 1, "", NO_WIN
        try:
            codigo, salida, errores = progreso.correr(script_cmd(m.group(1), *shlex.split(m.group(2) or "")), (entrada or "").encode("utf-8"), timeout,
                                                      cwd=self.casa, creationflags=0x08000000,
                                                      env={**os.environ, "PYTHONIOENCODING": "utf-8", perfil.VARIABLE: self.id_servidor})      # sin esto los acentos llegan rotos
        except subprocess.TimeoutExpired:
            raise TimeoutError(f"Tardó más de {timeout} segundos y se canceló. Prueba otra vez.")
        return codigo, salida.decode("utf-8", "replace"), errores.decode("utf-8", "replace")

    def root(self, comando, extra="", timeout=60):
        return 1, "", NO_WIN

    def json_remoto(self, args):
        if args == "--json":
            return estado_windows()
        if args == "--procesos":
            _winsrv()
            import pc_windows
            return pc_windows.lista_procesos(_memoria_pc())
        if args == "--jugadores --json":
            _winsrv()
            import novamc
            return novamc.info_jugadores()
        if args == "--registros":
            _winsrv()
            import novamc
            return novamc.registros()
        if args == "--seguridad":
            _winsrv()
            import novamc
            return novamc.revisar_servidor()
        raise RuntimeError(NO_WIN)

    def _ruta(self, ruta):
        ruta = ruta[2:] if ruta.startswith("~/") else ruta
        return ruta if os.path.isabs(ruta) else os.path.join(self.casa, ruta)

    def bajar(self, ruta, destino_local):
        progreso.copiar_ruta(self._ruta(ruta), destino_local)

    def leer_bytes(self, ruta):
        with open(self._ruta(ruta), "rb") as f:
            return f.read()

    def escribir_bytes(self, ruta, datos, modo=None):
        destino = self._ruta(ruta)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino + ".nuevo", "wb") as f:
            f.write(datos)
            f.flush()
            os.fsync(f.fileno())
        os.replace(destino + ".nuevo", destino)


class HuellaCambiada(Exception):
    """El certificado de la PC del servidor no es el que se guardo al emparejar (como la llave SSH cambiada)."""
    def __init__(self, huella):
        super().__init__("la PC del servidor no es la misma de antes")
        self.huella = huella


CABECERA_AGENTE = "X-BlockHost-Credencial"
CABECERA_SERVIDOR = "X-Servidor"            # cual servidor de la PC: en la respuesta, el abierto; en la peticion, el que se ve en pantalla
MOTIVOS = ("pausa", "vencida", "espera", "rechazada")          # por que no hay acceso (ver agente.py)
NO_AGENTE = "Esto se hace en la PC del servidor."
CONOCIDOS = pareo.ServidoresConocidos(os.path.join(DATOS, "servidores-agente.json"))


MAX_RESPUESTA = 64 << 20          # lo mas que se lee de una respuesta de la PC del servidor


class SesionAgente(_Comun):
    """Modo agente: la PC del servidor tiene BlockDeck en segundo plano y esta app le reenvia las /api/*
    por TLS (certificado fijado por su huella) con la credencial que dio al emparejar."""
    modo = "agente"

    def __init__(self, info):
        self.cli = None
        self.id, self.nombre = info["id"], info.get("nombre") or ""
        self.ip, self.puerto = info["ip"], int(info["puerto"])
        self.huella = _huella_normal(info.get("huella"))      # None (no valida) -> nunca conecta
        self._credencial = info["credencial"]
        self.macs = info.get("macs") or []
        self.host, self.usuario, self._pw = self.ip, "", None
        self.modo_real = None
        self.protocolo = None
        self.permiso, self.medida = "dueno", []

    @property
    def conectado(self):
        return self._pw is not None

    def _conexion(self, timeout):
        """Conexion TLS ya comprobada: la huella se compara ANTES de mandar la credencial."""
        try:
            con, vista = _tls_agente(self.ip, self.puerto, timeout=5)
        except (OSError, ValueError) as e:
            raise ConnectionError(f"No se pudo conectar con {self.ip}. Revisa que esté prendida y en tu misma red.") from e
        if not _misma_huella(vista, self.huella):
            con.close()
            raise HuellaCambiada(vista)
        con.sock.settimeout(timeout)
        return con

    def pedir(self, metodo, ruta, cuerpo=None, timeout=60, servidor=None, contenido="application/json"):
        """-> (codigo, tipo, cuerpo) tal cual los da el agente. `servidor`: con cual cree la pantalla que esta trabajando."""
        r = self._pedir(metodo, ruta, cuerpo, timeout, servidor, contenido)
        if self.id == "local" and self.sin_acceso(r[0], r[2]) and self._releer_local():
            r = self._pedir(metodo, ruta, cuerpo, timeout, servidor, contenido)         # el agente de esta PC se reinicio: una vez mas
        return r

    def _releer_local(self):
        """Toma la credencial nueva de agente-local.json (misma huella). -> True si cambio."""
        nueva = sesion_agente_local()
        if nueva is None or nueva.huella != self.huella or nueva._credencial == self._credencial:
            return False
        self._credencial, self.puerto = nueva._credencial, nueva.puerto
        return True

    def _pedir(self, metodo, ruta, cuerpo, timeout, servidor=None, contenido="application/json"):
        con = self._conexion(timeout)
        try:
            cab = {CABECERA_AGENTE: self._credencial, **({CABECERA_SERVIDOR: servidor} if servidor else {})}
            if metodo == "POST":
                cab["Content-Type"] = contenido
            con.request(metodo, ruta, body=(cuerpo or b"{}") if metodo == "POST" else None, headers=cab)
            r = con.getresponse()
            abierto = r.getheader(CABECERA_SERVIDOR) or ""          # una PC con un BlockDeck de antes solo tiene uno
            self.servidor = abierto if perfil.ID_OK.fullmatch(abierto) else None
            datos = r.read(MAX_RESPUESTA + 1)
            if len(datos) > MAX_RESPUESTA:                # una respuesta sin fin no llena la memoria
                raise ConnectionError("La PC del servidor contestó algo raro. Actualiza BlockDeck en las dos PCs.")
            return r.status, r.getheader("Content-Type") or "application/json; charset=utf-8", datos
        except (OSError, http.client.HTTPException) as e:
            raise ConnectionError("La PC del servidor no contestó. Prueba otra vez.") from e
        finally:
            con.close()

    @staticmethod
    def sin_acceso(codigo, cuerpo):
        """401 {"error":"sin_acceso"} = le quitaron el acceso a esta PC (sin_sesion es otra cosa)."""
        if codigo != 401:
            return False
        try:
            return json.loads(cuerpo).get("error") == "sin_acceso"
        except (ValueError, AttributeError):
            return False

    @staticmethod
    def motivo(cuerpo):
        """Por que no hay acceso ("" = se lo quitaron, o esa PC tiene un BlockDeck de antes). `cuerpo` ya paso por sin_acceso."""
        motivo = json.loads(cuerpo).get("motivo")
        return motivo if motivo in MOTIVOS else ""

    def conectar(self):
        codigo, _, cuerpo = self.pedir("GET", "/api/sesion", timeout=15)
        if self.sin_acceso(codigo, cuerpo):
            raise PermissionError(self.motivo(cuerpo))
        if codigo != 200:
            raise ConnectionError(f"La PC del servidor no pudo contestar (código {codigo}). Prueba otra vez.")
        try:
            info = json.loads(cuerpo)
            self.modo_real, self.protocolo = info.get("modo"), info.get("protocolo")
            self.permiso = info.get("permiso") or "dueno"      # un BlockDeck de antes no manda permiso: podia hacer todo
            self.medida = [m for m in info.get("medida") or [] if isinstance(m, str)]
            if isinstance(info.get("medida"), list):
                self.permiso = permisos.MEDIDA
            elif self.permiso not in permisos.PERMISOS:        # de un BlockDeck mas nuevo
                self.permiso = permisos.MIRAR
        except (ValueError, AttributeError):
            raise ConnectionError("La PC del servidor contestó algo raro. Actualiza BlockDeck en las dos PCs.")
        self._pw = ""                            # los chequeos de siempre (SESION._pw is None) pasan

    def cerrar(self):
        self._pw = None

    def bajar(self, ruta, destino_local):
        archivo = ruta.rsplit("/", 1)[-1]
        con = self._conexion(1800)
        try:
            pedido = "/api/agente/bajar?archivo=" + urllib.parse.quote(archivo)
            cab = {CABECERA_AGENTE: self._credencial, **({CABECERA_SERVIDOR: self.servidor} if self.servidor else {})}
            con.request("GET", pedido, headers=cab)
            r = con.getresponse()
            if r.status != 200:
                cuerpo = r.read(4000)
                if self.sin_acceso(r.status, cuerpo):
                    self.cerrar()
                    raise PermissionError("Ya no tienes acceso a esta PC.")
                try:
                    error = json.loads(cuerpo).get("error")
                except (ValueError, AttributeError):
                    error = None
                if error == "otro_servidor":
                    raise RuntimeError("Ese respaldo ya no está. Elige otro de la lista.")
                raise RuntimeError(error or f"No se pudo copiar (código {r.status}). Prueba otra vez.")
            largo = (r.getheader("Content-Length") or "").strip()
            if not (largo.isascii() and largo.isdecimal()):       # sin largo se leeria hasta que la otra PC quiera: se llenaria el disco
                raise RuntimeError(MAL_COPIADO)
            with open(destino_local, "wb") as f:
                progreso.copiar(r, f, int(largo))
        finally:
            con.close()
        huella = self._huella_de(pedido, cab)
        if huella and huella != progreso.huella(destino_local):
            raise RuntimeError(MAL_COPIADO)

    def _huella_de(self, pedido, cab):
        """La del archivo que esta alla. None si esa PC tiene un BlockDeck de antes, que no la dice: queda lo que se sabe por el tamano."""
        con = self._conexion(1800)
        try:
            con.request("GET", pedido + "&huella=1", headers=cab)
            r = con.getresponse()
            if r.status != 200 or not (r.getheader("Content-Type") or "").startswith("application/json"):
                return None
            huella = json.loads(r.read(4000)).get("huella")
            return huella if isinstance(huella, str) and HUELLA_OK.match(huella) else None
        except (OSError, ValueError, AttributeError, http.client.HTTPException) as e:
            raise ConnectionError(CORTADA) from e
        finally:
            con.close()

    # lo demas lo hace el agente (las rutas se le reenvian); aqui solo responde "no"
    def sincronizar(self):
        return []

    def guardar_macs(self):
        pass

    def ejecutar(self, comando, entrada=None, timeout=60):
        if self._pw is None:
            raise PermissionError("La sesión se cerró. Vuelve a entrar.")
        return 1, "", NO_AGENTE

    def json_remoto(self, args):
        raise RuntimeError(NO_AGENTE)

    def leer_bytes(self, ruta):
        raise RuntimeError(NO_AGENTE)

    def escribir_bytes(self, ruta, datos, modo=None):
        raise RuntimeError(NO_AGENTE)


def sesion_agente_local():
    """SesionAgente con el agente de esta misma PC (agente-local.json), sin conectar; None si no esta vivo."""
    d = _agente_local()
    if not d:
        return None
    return SesionAgente({"id": "local", "nombre": socket.gethostname(), "ip": "127.0.0.1", "puerto": d["puerto"],
                         "huella": d["huella"], "credencial": d["credencial"]})


def _memoria_pc():
    import psutil
    vm, sw = psutil.virtual_memory(), psutil.swap_memory()
    mb = lambda b: round(b / 1048576, 1)
    return {"total_mb": mb(vm.total), "disponible_mb": mb(vm.available), "usada_mb": mb(vm.total - vm.available), "usada_pct": vm.percent, "cache_mb": 0,
            "swap_total_mb": mb(sw.total), "swap_usada_mb": mb(sw.used), "swap_pct": sw.percent}


MUESTRA_CPU_S = 0.4          # con menos, el uso del procesador salta de 0 a 100


def estado_windows():
    """El mismo informe que novamc.py --json, hecho con psutil (lo que usa la pagina Inicio)."""
    import psutil
    w = _winsrv()
    import novamc
    import pc_windows
    psutil.cpu_percent()          # empieza a contar aqui: lo que se tarda en leer lo demas ya sirve de muestra
    desde = time.monotonic()
    e, memoria = w.estado(), _memoria_pc()
    pc = pc_windows.resumen(w, memoria["usada_mb"])
    casa = os.path.expanduser("~")
    d = psutil.disk_usage(casa)
    mc = novamc.info_minecraft()
    estado_txt = "active (running)" if e["activo"] else "failed (failed)" if e["frenado"] or e["caido"] else "inactive (dead)"
    srv = {"activo": e["activo"], "estado": estado_txt, "arranque_auto": False, "reinicios": e["caidas"],
           "memoria_mb": e["memoria_mb"], "activo_s": e["activo_s"], "pid": e["pid"]}
    respaldos = novamc.respaldos()
    time.sleep(max(0.0, MUESTRA_CPU_S - (time.monotonic() - desde)))
    r = {"fecha": datetime.now().isoformat(timespec="seconds"),
         "sistema": {"hostname": socket.gethostname(), "os": "Windows", "nucleos": psutil.cpu_count(), "carga": [0, 0, 0],
                     "modo_arranque": "", **pc["sistema"]},
         "red": pc["red"], "procesos": pc["procesos"],
         "cpu": {"uso_pct": psutil.cpu_percent()},
         "memoria": memoria,
         "temperatura": {"sensores": {}, "max_c": None},
         "disco": {"total_gb": round(d.total / 1e9, 1), "libre_gb": round(d.free / 1e9, 1), "usado_pct": d.percent},
         "servicios": {"minecraft": srv}, "minecraft": mc, "respaldos": respaldos}
    a = []
    if e["frenado"]:
        a.append({"nivel": "CRITICO", "mensaje": "El servidor se cayó varias veces seguidas y se quedó apagado. Mira 'Qué pasó'."})
    elif e["caido"]:
        a.append({"nivel": "CRITICO", "mensaje": "El servidor se cerró solo. BlockDeck lo vuelve a prender."})
    if d.percent > 90:
        a.append({"nivel": "CRITICO", "mensaje": f"El disco está casi lleno ({d.percent:.0f}%). Borra respaldos o mundos viejos."})
    r["alertas"] = a
    r["salud"] = "CRITICO" if any(x["nivel"] == "CRITICO" for x in a) else "AVISO" if a else "OK"
    return r


def vigilar_windows():
    """Mientras BlockDeck esta abierto en Windows se asegura de que el vigilante (winsrv.py guardian) este corriendo.
    El vigilante va aparte: vuelve a prender el servidor si se cae (con freno: 4 caidas en 5 minutos),
    evita que la PC se duerma con jugadores y hace el respaldo diario, aunque se cierre esta ventana."""
    while True:
        try:
            with EN_USO.usando():
                w = _winsrv()
                for p in perfil.todos():
                    w.lanzar_guardian(p)
        except Exception:
            pass
        time.sleep(30)


class _Activa:
    """La sesion en uso (remota o local). Todo el codigo usa SESION.algo y esto lo pasa a la sesion actual."""
    def __init__(self, sesion):
        object.__setattr__(self, "_actual", sesion)

    def usar(self, sesion):
        vieja = self._actual
        if vieja is not sesion:
            try:
                vieja.cerrar()
            except Exception:
                pass
        object.__setattr__(self, "_actual", sesion)

    def __getattr__(self, nombre):
        return getattr(self._actual, nombre)

    def __setattr__(self, nombre, valor):
        setattr(self._actual, nombre, valor)


REMOTA = Sesion()
SESION = _Activa(REMOTA)
