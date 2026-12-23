#!/usr/bin/env python3
"""BlockHost en Windows - Minecraft encerrado: ni el ni sus mods pueden leer los archivos de la persona ni las llaves de BlockHost.

En Linux esto lo hace systemd. Aqui Java se lanza con un permiso recortado (un "restricted token" de integridad baja, como las
pestañas de un navegador), que no pide administrador. Windows revisa dos veces cada archivo: si la persona puede abrirlo y si puede
el encierro. El encierro solo puede con lo de Windows, con su Java (leer) y con la carpeta de su servidor.

Cada servidor tiene su identidad (un SID inventado): tampoco lee la carpeta de otro. Lo que queda: puede usar internet y la red,
leer lo que la persona haya abierto a todos los usuarios de la PC (por ejemplo otro disco) y ver los nombres de lo que hay al lado
de la carpeta del servidor, sin abrirlo: Java lo necesita para resolver sus rutas.

encierro.json, en los datos del servidor, recuerda como prendio la ultima vez. La primera vez que un servidor prende encerrado puede
fallar (un mod que de verdad necesita algo de afuera): la siguiente prende sin encierro y Ajustes > Seguridad lo dice.
"""
import contextlib
import ctypes
import hashlib
import os
import shutil
import struct
import subprocess
from ctypes import wintypes

TODOS, USUARIOS, RESTRINGIDO, SISTEMA = "S-1-1-0", "S-1-5-32-545", "S-1-5-12", "S-1-5-18"
BAJA = "S-1-16-4096"                       # integridad baja: no toca a los demas programas
LEER, CAMBIAR = 0x1200A9, 0x1301BF         # leer y ejecutar; y ademas escribir y borrar, pero no dar permisos
VER_NOMBRES = 0x100001                     # que hay en una carpeta, sin abrir nada
HEREDAN = 0x3                              # tambien lo que se cree adentro
READ_CONTROL, WRITE_DAC, WRITE_OWNER = 0x20000, 0x40000, 0x80000
DACL, ETIQUETA = 0x4, 0x10
ENLACES = (0xA000000C, 0xA0000003)         # symlink y junction: un mod podria dejar uno que apunte a otra carpeta
SUSPENDIDO, UNICODE, CON_LISTA = 0x4, 0x400, 0x80000
SOLO_ESTAS_ASAS = 0x20002              # PROC_THREAD_ATTRIBUTE_HANDLE_LIST
PRIVILEGIOS_FUERA, SIN_ADMIN = 0x1, 0x4
SOLO_LO_SUYO = 0xFF                        # del escritorio: ni portapapeles, ni ventanas de otros, ni apagar la PC
PRUEBA = "BLOCKHOST_PRUEBA_SIN_ENCIERRO"     # el java de las pruebas es Python, que vive en la carpeta de la persona
ENTORNO = ("SystemRoot", "windir", "SystemDrive", "ComSpec", "PATHEXT", "OS", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
           "PROCESSOR_IDENTIFIER", "PROCESSOR_LEVEL", "PROCESSOR_REVISION", "ProgramData", "TZ")


class NoSePudo(OSError):
    """El encierro no se pudo armar. str() es para el registro."""


def sid_de(ident):
    """El SID de ese servidor: siempre el mismo, y de nadie mas."""
    return "S-1-5-80-" + "-".join(str(n) for n in struct.unpack("<5I", hashlib.sha1(b"BlockHost servidor " + ident.encode()).digest()))


def _bytes_sid(sid):
    partes = [int(x) for x in sid.split("-")[1:]]
    return struct.pack("<BB", partes[0], len(partes) - 2) + partes[1].to_bytes(6, "big") + struct.pack(f"<{len(partes) - 2}I", *partes[2:])


class _SidAttr(ctypes.Structure):
    _fields_ = [("sid", ctypes.c_char_p), ("atributos", wintypes.DWORD)]


class _Inicio(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("reservado", wintypes.LPWSTR), ("escritorio", wintypes.LPWSTR), ("titulo", wintypes.LPWSTR),
                *((n, wintypes.DWORD) for n in ("x", "y", "ancho", "alto", "xc", "yc", "relleno", "banderas")),
                ("mostrar", wintypes.WORD), ("cb2", wintypes.WORD), ("reservado2", ctypes.c_void_p),
                ("entrada", wintypes.HANDLE), ("salida", wintypes.HANDLE), ("error", wintypes.HANDLE)]


class _InicioConLista(ctypes.Structure):
    _fields_ = [("inicio", _Inicio), ("lista", ctypes.c_void_p)]


class _Proceso(ctypes.Structure):
    _fields_ = [("proceso", wintypes.HANDLE), ("hilo", wintypes.HANDLE), ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


def _apis():
    k, a = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("advapi32", use_last_error=True)
    P, H, D = ctypes.c_void_p, wintypes.HANDLE, wintypes.DWORD
    for dll, nombre, vuelve, args in (
            (k, "GetCurrentProcess", H, ()), (k, "CloseHandle", wintypes.BOOL, (H,)), (k, "LocalFree", P, (P,)),
            (k, "CreateFileW", H, (wintypes.LPCWSTR, D, D, P, D, D, H)), (k, "ResumeThread", D, (H,)), (k, "TerminateProcess", wintypes.BOOL, (H, D)),
            (k, "CreateJobObjectW", H, (P, wintypes.LPCWSTR)), (k, "SetInformationJobObject", wintypes.BOOL, (H, ctypes.c_int, P, D)),
            (k, "AssignProcessToJobObject", wintypes.BOOL, (H, H)),
            (k, "InitializeProcThreadAttributeList", wintypes.BOOL, (P, D, D, P)), (k, "DeleteProcThreadAttributeList", None, (P,)),
            (k, "UpdateProcThreadAttribute", wintypes.BOOL, (P, D, ctypes.c_size_t, P, ctypes.c_size_t, P, P)),
            (a, "OpenProcessToken", wintypes.BOOL, (H, D, P)), (a, "GetTokenInformation", wintypes.BOOL, (H, ctypes.c_int, P, D, P)),
            (a, "SetTokenInformation", wintypes.BOOL, (H, ctypes.c_int, P, D)),
            (a, "CreateRestrictedToken", wintypes.BOOL, (H, D, D, P, D, P, D, P, P)),
            (a, "ConvertStringSecurityDescriptorToSecurityDescriptorW", wintypes.BOOL, (wintypes.LPCWSTR, D, P, P)),
            (a, "ConvertSidToStringSidW", wintypes.BOOL, (P, P)), (a, "GetSecurityDescriptorDacl", wintypes.BOOL, (P, P, P, P)),
            (a, "GetKernelObjectSecurity", wintypes.BOOL, (H, D, P, D, P)), (a, "SetKernelObjectSecurity", wintypes.BOOL, (H, D, P)),
            (a, "CreateProcessAsUserW", wintypes.BOOL, (H, wintypes.LPCWSTR, wintypes.LPWSTR, P, P, wintypes.BOOL, D, P, wintypes.LPCWSTR, P, P))):
        f = getattr(dll, nombre)
        f.restype, f.argtypes = vuelve, args
    return k, a


def _bien(ok, que):
    if not ok:
        raise NoSePudo(f"{que}: {ctypes.FormatError(ctypes.get_last_error()).strip()}")


# ---------------------------------------------------------------- permisos de carpetas
def _entradas(sd):
    """(version, [(banderas, tipo, entrada en bytes)]) de quien puede abrir algo, segun su descriptor."""
    dacl = struct.unpack_from("<I", sd, 16)[0]
    if not dacl:
        return 2, []
    version, _, _, cuantas, _ = struct.unpack_from("<BBHHH", sd, dacl)
    p, lista = dacl + 8, []
    for _ in range(cuantas):
        tipo, banderas, mide = struct.unpack_from("<BBH", sd, p)
        lista.append((banderas, tipo, sd[p:p + mide]))
        p += mide
    return version, lista


def _descriptor(sd, version, entradas, sacl=b""):
    """Un descriptor nuevo con esas entradas. Las propias van antes que las heredadas (0x10), como pide Windows."""
    entradas = [e for b, e in entradas if not b & 0x10] + [e for b, e in entradas if b & 0x10]
    cuerpo = b"".join(entradas)
    acl = struct.pack("<BBHHH", version, 0, 8 + len(cuerpo), len(entradas), 0) + cuerpo
    marcas = 0x8004 | (struct.unpack_from("<H", sd, 2)[0] & 0x1400) | (0x10 if sacl else 0)
    return struct.pack("<BBHIIII", 1, 0, marcas, 0, 0, 20 if sacl else 0, 20 + len(sacl)) + sacl + acl


def _con_permiso(sd, sids, derechos, heredan, bajar):
    """El descriptor `sd` con una entrada mas para cada uno."""
    version, viejas = _entradas(sd)
    nuevas = [(0, struct.pack("<BBHI", 0, heredan, 8 + len(s), derechos) + s) for s in sids]
    e = _bytes_sid(BAJA)
    etiqueta = struct.pack("<BBHHH", 2, 0, 16 + len(e), 1, 0) + struct.pack("<BBHI", 0x11, heredan, 8 + len(e), 1) + e if bajar else b""
    return _descriptor(sd, version, [(b, x) for b, _, x in viejas] + nuevas, etiqueta)


def _cambiar(k, a, ruta, que, nuevo):
    """Lee el descriptor de `ruta` y le pone el que diga nuevo(descriptor), si dice alguno. Nunca al otro lado de un enlace."""
    larga = ruta if ruta.startswith("\\\\") else "\\\\?\\" + ruta
    h = k.CreateFileW(larga, READ_CONTROL | WRITE_DAC | (WRITE_OWNER if que & ETIQUETA else 0), 7, None, 3, 0x02200000, None)
    _bien(h != wintypes.HANDLE(-1).value, "CreateFile")
    try:
        caja, mide = ctypes.create_string_buffer(4096), wintypes.DWORD()
        if not a.GetKernelObjectSecurity(h, que, caja, len(caja), ctypes.byref(mide)):
            caja = ctypes.create_string_buffer(mide.value)
            _bien(a.GetKernelObjectSecurity(h, que, caja, len(caja), ctypes.byref(mide)), "GetKernelObjectSecurity")
        sd = nuevo(caja.raw[:mide.value])
        if sd is not None:
            _bien(a.SetKernelObjectSecurity(h, que, sd), "SetKernelObjectSecurity")
        return sd is not None
    finally:
        k.CloseHandle(h)


def _ve_nombres(sd, s):
    """Ya hay una entrada que le deja a `s` ver que hay en la carpeta (no basta con que aparezca: puede ser solo para cambiar permisos)."""
    return any(tipo == 0 and not banderas & 0x8 and struct.unpack_from("<I", x, 4)[0] & 0x1 and x[8:] == s for banderas, tipo, x in _entradas(sd)[1])


def _dar(k, a, ruta, sids, derechos, heredan, bajar=False, ya=lambda sd, s: s in sd):
    """`sids`: el del encierro y el de la persona. Hacen falta los dos: en una carpeta privada de Python la persona solo puede por ser
    la duenia, y eso no le vale a un permiso recortado. `ya(sd, sid)`: si ese ya tiene lo que hace falta."""
    def nuevo(sd):
        faltan = [s for s in sids if not ya(sd, s)]
        return _con_permiso(sd, faltan, derechos, heredan, bajar) if faltan or (bajar and _bytes_sid(BAJA) not in sd) else None
    return _cambiar(k, a, ruta, DACL | (ETIQUETA if bajar else 0), nuevo)


def permitir(carpeta, sid, derechos, bajar=False):
    """Toda la carpeta para el encierro. Se revisa cada vez: lo que se movio de otro lado (un mundo restaurado) llega sin permiso.
    -> cuantas cosas no lo tenian"""
    k, a = _apis()
    sids, pendientes = (_bytes_sid(sid), _bytes_sid(_yo(k, a))), [os.path.abspath(carpeta)]
    cambiados = _dar(k, a, pendientes[0], sids, derechos, HEREDAN, bajar)
    while pendientes:
        with os.scandir(pendientes.pop()) as cosas:
            for c in cosas:
                try:
                    if getattr(c.stat(follow_symlinks=False), "st_reparse_tag", 0) in ENLACES:
                        continue
                    es_carpeta = c.is_dir(follow_symlinks=False)
                    cambiados += _dar(k, a, c.path, sids, derechos, HEREDAN if es_carpeta else 0, bajar)
                except OSError:          # se borro mientras se miraba, o no es de la persona: Minecraft dira si le hacia falta
                    continue
                if es_carpeta:
                    pendientes.append(c.path)
    return cambiados


def _de_todos(ruta):
    """Ya lo puede leer cualquier usuario de la PC (Archivos de programa, C:\\Users)."""
    k, a = _apis()
    visto = []
    try:
        _cambiar(k, a, ruta, DACL, visto.append)
    except NoSePudo:          # ni la persona puede cambiarle el permiso: es de Windows
        return True
    return any(_bytes_sid(s) in visto[0] for s in (TODOS, USUARIOS))


def _arriba(ruta):
    """Las carpetas que la contienen, hasta la personal: mas arriba ya son de todos."""
    ruta, casa = os.path.dirname(os.path.abspath(ruta)), os.path.normcase(os.path.expanduser("~"))
    while os.path.dirname(ruta) != ruta:
        yield ruta
        if os.path.normcase(ruta) == casa:
            return
        ruta = os.path.dirname(ruta)


def carpeta_java(java):
    """La carpeta de Java: la de arriba de ...\\bin\\java.exe. None si Java no esta asi, o si esa carpeta es la personal,
    una de mas arriba o la raiz de un disco: darle permiso de leer seria darselo a todo lo que hay adentro."""
    java = os.path.abspath(java)
    bin_ = os.path.dirname(java)
    if os.path.basename(java).lower() not in ("java.exe", "javaw.exe", "java") or os.path.basename(bin_).lower() != "bin":
        return None
    de_java = os.path.dirname(bin_)
    casa, d = os.path.normcase(os.path.abspath(os.path.expanduser("~"))), os.path.normcase(de_java)
    if os.path.dirname(de_java) == de_java or d == casa or casa.startswith(d.rstrip("\\/") + os.sep):
        return None
    return de_java


def preparar(carpeta, java, temporal, sid, anotar=None):
    """Deja al encierro lo unico que puede tocar."""
    k, a = _apis()
    shutil.rmtree(temporal, ignore_errors=True)
    os.makedirs(temporal, exist_ok=True)
    permitir(carpeta, sid, CAMBIAR, bajar=True)
    permitir(temporal, sid, CAMBIAR, bajar=True)
    de_java = carpeta_java(java)
    if de_java is None:
        if anotar:
            anotar(f"encierro: Java no está en su carpeta bin ({java}); no se le dan permisos a la carpeta de arriba")
    elif not _de_todos(de_java):
        permitir(de_java, sid, LEER)
    for ruta in dict.fromkeys(r for x in (carpeta, temporal, de_java) if x for r in _arriba(x)):
        if not _de_todos(ruta):
            _dar(k, a, ruta, (_bytes_sid(sid), _bytes_sid(_yo(k, a))), VER_NOMBRES, 0, ya=_ve_nombres)          # Java mira los nombres de cada
            # carpeta de arriba (toRealPath): una privada de Python, o de un BlockHost abierto como administrador, solo deja a sus duenios


def olvidar(carpetas, sid):
    """Quita al encierro de las carpetas de arriba (al borrar el servidor o desinstalar)."""
    k, a = _apis()
    sid, yo = _bytes_sid(sid), _bytes_sid(_yo(k, a))
    de_la_persona = struct.pack("<BBHI", 0, 0, 8 + len(yo), VER_NOMBRES) + yo          # la que puso preparar() arriba, tal cual

    def sin_el(sd):
        version, viejas = _entradas(sd)
        if sid not in sd and de_la_persona not in sd:
            return None
        return _descriptor(sd, version, [(b, x) for b, _, x in viejas if sid not in x and x != de_la_persona])
    for ruta in dict.fromkeys(r for x in carpetas for r in _arriba(x)):
        try:
            _cambiar(k, a, ruta, DACL, sin_el)
        except NoSePudo:
            pass


# ---------------------------------------------------------------- el permiso recortado
def _info(a, token, clase):
    mide = wintypes.DWORD()
    a.GetTokenInformation(token, clase, None, 0, ctypes.byref(mide))
    caja = ctypes.create_string_buffer(mide.value)
    _bien(a.GetTokenInformation(token, clase, caja, len(caja), ctypes.byref(mide)), "GetTokenInformation")
    return caja


def _texto_sid(k, a, puntero):
    texto = wintypes.LPWSTR()
    _bien(a.ConvertSidToStringSidW(puntero, ctypes.byref(texto)), "ConvertSidToStringSid")
    try:
        return texto.value
    finally:
        k.LocalFree(ctypes.cast(texto, ctypes.c_void_p))


def _yo(k, a):
    """El SID de la persona."""
    token = wintypes.HANDLE()
    _bien(a.OpenProcessToken(k.GetCurrentProcess(), 0x8, ctypes.byref(token)), "OpenProcessToken")
    try:
        return _texto_sid(k, a, struct.unpack_from("P", _info(a, token, 1), 0)[0])
    finally:
        k.CloseHandle(token)


def _sesion(k, a, token):
    """El SID de esta sesion de Windows: sin el, un programa no puede ni iniciar sus ventanas. None si no hay (al prender la PC)."""
    caja = _info(a, token, 2)          # TokenGroups
    paso, inicio = ctypes.sizeof(_SidAttr), ctypes.alignment(_SidAttr)
    for i in range(struct.unpack_from("<I", caja, 0)[0]):
        puntero, atributos = struct.unpack_from("<QI" if inicio == 8 else "<II", caja, inicio + i * paso)
        if atributos & 0xC0000000 == 0xC0000000:
            return _texto_sid(k, a, puntero)
    return None


def _token(k, a, sid):
    """Una copia recortada del permiso de este programa."""
    propio, nuevo = wintypes.HANDLE(), wintypes.HANDLE()
    _bien(a.OpenProcessToken(k.GetCurrentProcess(), 0x2 | 0x1 | 0x8 | 0x80, ctypes.byref(propio)), "OpenProcessToken")
    try:
        sesion = _sesion(k, a, propio)
        puede = [TODOS, USUARIOS, RESTRINGIDO, sid] + ([sesion] if sesion else [])
        lista = (_SidAttr * len(puede))(*((_bytes_sid(s), 0) for s in puede))
        _bien(a.CreateRestrictedToken(propio, PRIVILEGIOS_FUERA | SIN_ADMIN, 0, None, 0, None, len(puede), lista, ctypes.byref(nuevo)), "CreateRestrictedToken")
    finally:
        k.CloseHandle(propio)
    try:
        baja = _SidAttr(_bytes_sid(BAJA), 0x20)
        _bien(a.SetTokenInformation(nuevo, 25, ctypes.byref(baja), ctypes.sizeof(baja) + len(_bytes_sid(BAJA))), "TokenIntegrityLevel")
        sd, acl, hay, defecto = ctypes.c_void_p(), ctypes.c_void_p(), wintypes.BOOL(), wintypes.BOOL()
        texto = f"D:(A;;GA;;;{_yo(k, a)})(A;;GA;;;{SISTEMA})(A;;GA;;;{sid})"          # lo que Java cree para el mismo
        _bien(a.ConvertStringSecurityDescriptorToSecurityDescriptorW(texto, 1, ctypes.byref(sd), None), "TokenDefaultDacl")
        try:
            a.GetSecurityDescriptorDacl(sd, ctypes.byref(hay), ctypes.byref(acl), ctypes.byref(defecto))
            _bien(a.SetTokenInformation(nuevo, 6, ctypes.byref(acl), ctypes.sizeof(acl)), "SetTokenInformation")
        finally:
            k.LocalFree(sd)
        return nuevo
    except BaseException:
        k.CloseHandle(nuevo)
        raise


def _jaula(k, proceso):
    trabajo = k.CreateJobObjectW(None, None)
    _bien(trabajo, "CreateJobObject")
    try:
        limite = wintypes.DWORD(SOLO_LO_SUYO)
        _bien(k.SetInformationJobObject(trabajo, 4, ctypes.byref(limite), 4), "SetInformationJobObject")
        _bien(k.AssignProcessToJobObject(trabajo, proceso), "AssignProcessToJobObject")
    finally:
        k.CloseHandle(trabajo)          # los limites siguen mientras viva el proceso


def _entorno(temporal):
    """Solo lo de Windows: nada de la persona, y sus carpetas de siempre son la temporal."""
    raiz = os.environ.get("SystemRoot", r"C:\Windows")
    d = {n: os.environ[n] for n in ENTORNO if n in os.environ}
    d.update(PATH=f"{raiz}\\System32;{raiz}", **{n: temporal for n in ("TEMP", "TMP", "USERPROFILE", "APPDATA", "LOCALAPPDATA")})
    return "".join(f"{n}={v}\0" for n, v in sorted(d.items(), key=lambda x: x[0].upper())) + "\0"


@contextlib.contextmanager
def _solo_estas(k, asas):
    """La lista de lo unico que hereda el programa. Sin ella hereda tambien lo de quien lo prende (la salida del instalador, por
    ejemplo), y quien espera a que esa salida se cierre esperaria hasta que se apague Minecraft."""
    mide = ctypes.c_size_t()
    k.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(mide))          # esta primera vez solo dice cuanto mide
    lista = ctypes.create_string_buffer(mide.value)
    _bien(k.InitializeProcThreadAttributeList(lista, 1, 0, ctypes.byref(mide)), "InitializeProcThreadAttributeList")
    try:
        valores = (wintypes.HANDLE * len(asas))(*asas)          # Windows no la copia: tiene que vivir hasta lanzar el programa
        _bien(k.UpdateProcThreadAttribute(lista, 0, SOLO_ESTAS_ASAS, valores, ctypes.sizeof(valores), None, None), "UpdateProcThreadAttribute")
        yield ctypes.addressof(lista)
    finally:
        k.DeleteProcThreadAttributeList(lista)


def lanzar(cmd, cwd, sid, temporal, salida, banderas):
    """Como subprocess.Popen(cmd, stdin=nada, stdout=stderr=salida), encerrado. -> pid"""
    import msvcrt
    k, a = _apis()
    token = _token(k, a, sid)
    p = _Proceso()
    try:
        with open(os.devnull, "rb") as nada:
            asas = [msvcrt.get_osfhandle(f.fileno()) for f in (nada, salida)]
            for asa in asas:
                os.set_handle_inheritable(asa, True)
            inicio = _Inicio(cb=ctypes.sizeof(_InicioConLista), banderas=0x100, entrada=asas[0], salida=asas[1], error=asas[1])
            entorno = ctypes.create_unicode_buffer(_entorno(temporal))
            linea = ctypes.create_unicode_buffer(subprocess.list2cmdline(cmd))
            try:
                with _solo_estas(k, asas) as lista:
                    todo = _InicioConLista(inicio, lista)
                    _bien(a.CreateProcessAsUserW(token, cmd[0], linea, None, None, True, banderas | SUSPENDIDO | UNICODE | CON_LISTA, entorno, cwd,
                                                 ctypes.byref(todo), ctypes.byref(p)), "CreateProcessAsUser")
            finally:
                for asa in asas:
                    os.set_handle_inheritable(asa, False)
    finally:
        k.CloseHandle(token)
    try:
        _jaula(k, p.proceso)
        _bien(k.ResumeThread(p.hilo) != 0xFFFFFFFF, "ResumeThread")
        return p.pid
    except BaseException:
        k.TerminateProcess(p.proceso, 1)
        raise
    finally:
        k.CloseHandle(p.hilo)
        k.CloseHandle(p.proceso)


# ---------------------------------------------------------------- lo que usa winsrv
def _nota(w):
    return os.path.join(w.NOVA, "encierro.json")


def _temporal(w):
    return os.path.join(w.NOVA, "temporal")


def leer(w):
    d = w._leer_json(_nota(w), {})
    d = d if isinstance(d, dict) else {}
    return {**d, "fallo": None, "se_cayo": True} if d.get("fallo") == "caida" else d          # hasta la 1.5.0 una caida lo dejaba sin encierro


def _apuntar(w, **cambios):
    w._guardar_json(_nota(w), {**leer(w), **cambios})


def como_fue(w):
    """Antes de prender otra vez: si la anterior llego a prender encerrada, ya se sabe que puede. Si se cayo antes se anota para decirselo a la
    persona, pero el encierro sigue: si se quitara solo, a un mod le bastaria con tirar el servidor para salirse."""
    antes = leer(w)
    if antes.get("encerrado") and not antes.get("probado"):
        if w.termino_de_prender():
            _apuntar(w, probado=True, se_cayo=False)
        elif not os.path.exists(w.PARADO_F):
            _apuntar(w, se_cayo=True)


def prender(w, cmd, salida):
    """Lanza Minecraft encerrado. -> pid, o None si esta vez no toca o no se pudo."""
    if os.name != "nt" or os.environ.get(PRUEBA) or not w.opciones()["encerrado"]:
        _apuntar(w, encerrado=False)
        return None
    temporal, sid = _temporal(w), sid_de(w.PERFIL.id)
    try:
        preparar(w.DIR, cmd[0], temporal, sid, w._anotar)
        pid = lanzar([cmd[0], "-Djava.io.tmpdir=" + temporal, "-Duser.home=" + temporal, *cmd[1:]], w.DIR, sid, temporal, salida, w.FLAGS)
    except (OSError, struct.error, ValueError) as e:          # un permiso de Windows que no se entiende tampoco deja sin servidor
        w._anotar(f"no se pudo encerrar: {e}")
        if leer(w).get("probado"):          # en esta PC si se puede: algo lo impide ahora, y puede ser un mod
            raise RuntimeError("No se pudo encerrar Minecraft y no se prendió. Prueba otra vez. Si sigue igual, apaga Encerrar Minecraft en Ajustes.") from e
        _apuntar(w, encerrado=False, fallo=str(e)[:200])
        return None
    _apuntar(w, encerrado=True, fallo=None)          # si la vez pasada no se pudo, se intenta cada vez que prende
    return pid


def otra_vez(w):
    """La persona quiere que se encierre: desde la proxima vez que prenda, sin contar lo que paso antes."""
    w._guardar_json(_nota(w), {})


def estado(w):
    """"si", "no", "fallo", "caida" si encerrado todavia no ha podido prender, o "falta" si se aplica la proxima vez que prenda."""
    d = leer(w)
    if not w.opciones()["encerrado"]:
        return "no"
    return "fallo" if d.get("fallo") else "caida" if d.get("se_cayo") and not w.termino_de_prender() else "si" if d.get("encerrado") else "falta"


def quitar(w):
    if os.name == "nt":
        olvidar((w.DIR, _temporal(w)), sid_de(w.PERFIL.id))
    shutil.rmtree(_temporal(w), ignore_errors=True)
