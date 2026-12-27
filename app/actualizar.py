"""Actualizaciones de BlockDeck (GitHub Releases)."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

import diario
import firma
import internet
import perfil
from nucleo import ASSET_WINDOWS, BASE, DATOS, LOCK_F, LOG_F, RAIZ, REPO, REPOS, SISTEMA, VERSION, anotar, cargar, guardar
from sesiones import SESION, _agente_local, _winsrv
from ventanas import ES_VENTANA, despedirse


_ACT = {"hora": 0, "info": None}
# el paquete trae los dos: el segundo es una copia para los accesos directos y permisos de quien lo tenia como BlockHost
EXES = ("BlockDeck.exe", "BlockHost.exe")


def _version_tupla(v):
    nums = re.findall(r"\d+", str(v or ""))[:3]
    return tuple(int(x) for x in nums) + (0,) * (3 - len(nums))


MAX_JSON = 2 << 20           # lo que dice GitHub de una version (con sus notas)
MAX_PAQUETE = 400 << 20      # un paquete de BlockDeck pesa unos 40 MB


def _github(url, binario=False, timeout=20, maximo=MAX_JSON):
    """Lo que contesta GitHub, sin leer mas de `maximo` bytes: una respuesta sin fin no llena la memoria."""
    req = urllib.request.Request(url, headers={"User-Agent": "BlockDeck/" + VERSION, "Accept": "application/vnd.github+json"})
    with internet.abrir(req, timeout) as r:
        datos = r.read(maximo + 1)
    if len(datos) > maximo:
        raise RuntimeError("La descarga llegó dañada y no se usó. Prueba otra vez más tarde.")
    return datos if binario else json.loads(datos.decode("utf-8"))


def _bajar_paquete(url):
    """El paquete entero. Si la conexion se corta o se traba, sigue desde donde iba. Va contando el porcentaje para la ventana."""
    def avanza(lleva, total):
        with _DESC_LOCK:
            _DESC["pct"] = min(100, lleva * 100 // total) if total else None
    datos = internet.bajar(url, maximo=MAX_PAQUETE + 1, al_avanzar=avanza)
    if len(datos) > MAX_PAQUETE:
        raise RuntimeError("La descarga llegó dañada y no se usó. Prueba otra vez más tarde.")
    return datos


def _paquete_linux():
    """Nombre del paquete de esta PC Linux, o None si la arquitectura no esta soportada."""
    import actualizar_linux
    try:
        return actualizar_linux.nombre_paquete()
    except ValueError:
        return None


NOTAS_MAX = 6000          # letras de las novedades que se ensenan


def buscar_actualizacion(forzar=False):
    """{"actual", "nueva", "hay", "notas", "url", "puede_instalar"}. Revisa GitHub como mucho cada 6 horas."""
    if not forzar and _ACT["info"] and time.time() - _ACT["hora"] < 6 * 3600:
        return _ACT["info"]
    info = {"actual": VERSION, "nueva": None, "hay": False, "notas": "", "url": f"https://github.com/{REPO}/releases/latest",
            "puede_instalar": False, "error": None}
    try:
        rel = _github(f"https://api.github.com/repos/{REPO}/releases/latest")
        nueva = str(rel.get("tag_name") or "").lstrip("vV")
        info.update(nueva=nueva, notas=str(rel.get("body") or "")[:NOTAS_MAX])
        if str(rel.get("html_url") or "").startswith(tuple(f"https://github.com/{r}/" for r in REPOS)):
            info["url"] = rel["html_url"]
        assets = {a.get("name"): a.get("browser_download_url") for a in rel.get("assets") or [] if isinstance(a, dict)}
        # sin firmar todavia (build/firmar.py) es como si no estuviera publicada
        info["hay"] = bool(nueva) and _version_tupla(nueva) > _version_tupla(VERSION) and bool(assets.get(firma.ARCHIVO))
        paquete = ASSET_WINDOWS if SISTEMA == "windows" else _paquete_linux() if SISTEMA == "linux" else None
        info["puede_instalar"] = bool(info["hay"] and paquete and getattr(sys, "frozen", False)
                                      and assets.get(paquete)
                                      and _se_puede_escribir())     # carpeta protegida: "Descargar" abre la pagina
        _ACT["assets"] = assets
        info["assets"] = assets           # la descarga usa los de esta misma version (no los de una revision posterior)
    except Exception as e:
        anotar(f"buscar actualizacion: {type(e).__name__}: {str(e)[:150]}")
        info["error"] = "No se pudo revisar si hay una versión nueva. Revisa tu internet."
    _ACT.update(hora=time.time(), info=info)
    return info


def _script_actualizar(pid, raiz_nueva, base, raiz, exe, relanzar=None, agente_vivo=False, log=None):
    """Texto del .ps1 que cambia los archivos cuando BlockDeck se cierra y lo vuelve a abrir.
    Antes guarda la version que habia: si no se pueden copiar los archivos o la nueva no arranca, la deja como estaba."""
    q = lambda t: "'" + str(t).replace("'", "''") + "'"
    # relanzar: argumentos del agente (--agente) o de la ventana (--seccion x); agente_vivo: tambien se vuelve a abrir el agente
    if relanzar:
        abrir = f"Start-Process -FilePath {q(exe)} -ArgumentList @(" + ", ".join(q(a) for a in relanzar) + ")\n"
    else:
        abrir = f"Start-Process -FilePath {q(exe)}\n"
    if agente_vivo:
        abrir += f"Start-Process -FilePath {q(exe)} -ArgumentList @('--agente')\n"
    nombres = " or ".join(f"Name='{n}'" for n in EXES)
    de_aqui = " -or ".join(f"$_.ExecutablePath -eq {q(exe[:-len(os.path.basename(exe))] + n)}" for n in EXES)
    anterior = os.path.join(os.path.dirname(raiz_nueva.rstrip("\\/")), "anterior")
    return f"""$ErrorActionPreference = 'SilentlyContinue'
function Nota($t) {{ Add-Content -LiteralPath {q(log or LOG_F)} -Encoding UTF8 -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '  ' + $t) }}
# robocopy: 8 o mas = fallo
function Copiar($de, $a) {{ robocopy $de $a /MIR /R:10 /W:1 /NFL /NDL /NJH /NJS | Out-Null; return $LASTEXITCODE -lt 8 }}
# todo BlockDeck.exe de esta carpeta (agente, vigilante, otra ventana) tiene los archivos abiertos: se cierra
function Parar {{
  Get-CimInstance Win32_Process -Filter "{nombres}" | Where-Object {{ {de_aqui} }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force }}
  Start-Sleep -Seconds 1
}}
function Arranca {{
  try {{ $p = Start-Process -FilePath {q(exe)} -ArgumentList '--version' -WindowStyle Hidden -PassThru -ErrorAction Stop }} catch {{ return $false }}
  $null = $p.Handle
  if (-not $p.WaitForExit(60000)) {{ $p.Kill(); return $false }}
  return $p.ExitCode -eq 0
}}
Wait-Process -Id {pid} -Timeout 60
Start-Sleep -Seconds 1
# un respaldo o una instalacion a la mitad: se les deja terminar, hasta 10 minutos
$limite = (Get-Date).AddMinutes(10)
while ((Get-Date) -lt $limite -and (Get-CimInstance Win32_Process -Filter "{nombres}" | Where-Object {{ ({de_aqui}) -and $_.CommandLine -match '--script\\W+(respaldo|instalar_servidor|mundos_mods)\\.py' }})) {{ Start-Sleep -Seconds 2 }}
Parar
$bien = $false
if (-not (Copiar {q(base)} {q(anterior)})) {{ Nota 'la actualizacion no se aplico: no se pudo guardar la version anterior' }}
else {{
  $r1 = Copiar {q(os.path.join(raiz_nueva, 'app', '_internal'))} {q(os.path.join(base, '_internal'))}
  robocopy {q(raiz_nueva)} {q(raiz)} /E /XD _internal /R:10 /W:1 /NFL /NDL /NJH /NJS | Out-Null
  $r2 = $LASTEXITCODE -lt 8
  $bien = $r1 -and $r2 -and (Arranca)
  if (-not $bien) {{
    Parar
    if (Copiar {q(anterior)} {q(base)}) {{ Nota 'la actualizacion fallo: se dejo la version anterior' }}
    else {{ Nota 'la actualizacion fallo y no se pudo dejar la version anterior: reinstala BlockDeck'; exit 1 }}
  }}
}}
Remove-Item -LiteralPath {q(anterior)} -Recurse -Force
{abrir}if (-not $bien) {{ exit 1 }}
"""


# La ventana baja la version nueva sola (segundo plano) y la deja en DATOS/actualizacion con listo.json.
# Se aplica con "Reiniciar para actualizar" o la proxima vez que se abre BlockDeck. El agente sigue con
# instalar_actualizacion (usa el paquete ya bajado si es el mismo). Un cerrojo evita que dos procesos lo toquen a la vez.
_DESC = {"descargando": False, "lista": False, "error": None, "intentado": None}
_DESC_LOCK = threading.Lock()
CERROJO_VENCE_S = 600
JUNTO_AL_RELOJ = "--junto-al-reloj"          # el mismo que pone winsrv.poner_inicio_ventana
SECCION_OK = re.compile(r"[a-z]{1,20}(/[a-z]{1,20})?")


def _auto_f():
    # aparte de config.json: la ventana y el agente lo leen a la vez, y cada uno tiene su copia de CONFIG en memoria
    return os.path.join(DATOS, "actualizar.json")


def actualiza_sola():
    """False si la persona apago la actualizacion automatica en esta PC."""
    d = cargar(_auto_f(), {})
    return not (isinstance(d, dict) and d.get("sola") is False)


def poner_actualiza_sola(si):
    if not isinstance(si, bool):
        raise ValueError("Falta decir si se actualiza sola o no.")
    guardar(_auto_f(), {"sola": si})
    return 0, "BlockDeck se actualiza solo." if si else "BlockDeck ya no se actualiza solo. Te avisa cuando haya una versión nueva."


def _carpeta_act():
    return os.path.join(DATOS, "actualizacion")


def _tomar_cerrojo_act():
    """True si este proceso puede tocar DATOS/actualizacion (nadie mas la esta bajando o aplicando)."""
    ruta = os.path.join(DATOS, "actualizacion.lock")
    try:
        if time.time() - os.path.getmtime(ruta) > CERROJO_VENCE_S or _cerrojo_huerfano(ruta):
            os.remove(ruta)
    except OSError:
        pass
    try:
        fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except OSError:
        return False
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    return True


def _cerrojo_huerfano(ruta):
    """True si el cerrojo es de otro proceso que ya no existe (p. ej. la version vieja que aplico la
    actualizacion y salio sin soltarlo). Si no se puede leer el pid, se respeta hasta que vence."""
    try:
        import psutil
        with open(ruta, encoding="ascii") as f:
            pid = int(f.read().strip())
        return pid != os.getpid() and not psutil.pid_exists(pid)
    except (OSError, ValueError, ImportError):
        return False


def _mantener_cerrojo_act(cada_s=60):
    """Renueva la hora del cerrojo cada minuto hasta que se active el Event devuelto."""
    parar = threading.Event()

    def renovar():
        while not parar.wait(cada_s):
            try:
                os.utime(os.path.join(DATOS, "actualizacion.lock"))
            except OSError:
                pass
    threading.Thread(target=renovar, daemon=True).start()
    return parar


def fallo_antes(version):
    """True si ya se intento pasar de esta version a `version` y se volvio a abrir la misma: ese paquete no se reusa."""
    intento = cargar(os.path.join(_carpeta_act(), "intento.json"), None)
    return isinstance(intento, dict) and intento.get("desde") == VERSION and intento.get("hacia") == version


def _soltar_cerrojo_act():
    try:
        os.remove(os.path.join(DATOS, "actualizacion.lock"))
    except OSError:
        pass


def _paquete_actual():
    return _paquete_linux() if SISTEMA == "linux" else ASSET_WINDOWS


def _se_puede_escribir():
    """Hay que poder escribir donde esta instalado BlockDeck (en Linux se cambia la carpeta entera)."""
    try:
        destino = _destino_linux() if SISTEMA == "linux" else RAIZ
        prueba = os.path.join(destino, ".blockhost-prueba")
        open(prueba, "w").close()
        os.remove(prueba)
        return SISTEMA != "linux" or os.access(os.path.dirname(destino), os.W_OK)
    except OSError:
        return False


def _sha_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def _paquete_listo():
    """{"version","paquete","sha256","sistema","ruta"} si hay un paquete bajado, de este sistema y con la firma bien.
    La firma se revisa otra vez: el archivo pudo cambiar en el disco desde que se bajo."""
    try:
        with open(os.path.join(_carpeta_act(), "listo.json"), encoding="utf-8") as f:
            d = json.load(f)
        paquete = str(d.get("paquete") or "")
        version = str(d.get("version") or "")
        if d.get("sistema") != SISTEMA or paquete != _paquete_actual():
            return None
        with open(os.path.join(_carpeta_act(), firma.ARCHIVO), "rb") as f:
            esperado = firma.comprobar(f.read(firma.MAX_BYTES + 1), version).get(paquete)
        ruta = os.path.join(_carpeta_act(), paquete)
        if not esperado or _sha_archivo(ruta) != esperado:
            return None
        return {"version": version, "paquete": paquete, "sha256": esperado, "sistema": SISTEMA, "ruta": ruta}
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def huellas_publicadas(version):
    """{paquete: sha256} de una version ya publicada, segun su firma (para instalarla en otra PC)."""
    datos = _github(f"https://github.com/{REPO}/releases/download/v{version}/{firma.ARCHIVO}", binario=True, maximo=firma.MAX_BYTES)
    return firma.comprobar(datos, version)


def _descargar_paquete(info):
    """Baja el paquete de `info["nueva"]` y lo deja en DATOS/actualizacion solo si es el que dice la firma."""
    assets = info.get("assets") or _ACT.get("assets") or {}
    paquete = _paquete_actual()
    url, url_firma = assets.get(paquete), assets.get(firma.ARCHIVO)
    if not all(str(u).startswith(tuple(f"https://github.com/{r}/releases/download/" for r in REPOS)) for u in (url, url_firma)):
        raise RuntimeError("La descarga no viene de la página de BlockDeck. No se cambió nada.")
    carpeta = _carpeta_act()
    shutil.rmtree(carpeta, ignore_errors=True)
    os.makedirs(carpeta)
    firmado = _github(url_firma, binario=True, maximo=firma.MAX_BYTES)
    esperado = firma.comprobar(firmado, info["nueva"]).get(paquete)      # antes de bajar 40 MB
    if not esperado:
        raise firma.FirmaMala("La versión nueva no tiene la firma de BlockDeck. No se instaló.")
    parar = _mantener_cerrojo_act()       # una descarga lenta no debe parecer un cerrojo abandonado
    try:
        datos = _bajar_paquete(url)
    finally:
        parar.set()
    if hashlib.sha256(datos).hexdigest() != esperado:
        shutil.rmtree(carpeta, ignore_errors=True)
        raise RuntimeError("La descarga llegó dañada y no se usó. Prueba otra vez más tarde.")
    ruta = os.path.join(carpeta, paquete)
    with open(ruta + ".parte", "wb") as f:
        f.write(datos)
    os.replace(ruta + ".parte", ruta)
    with open(os.path.join(carpeta, firma.ARCHIVO), "wb") as f:
        f.write(firmado)
    listo = {"version": info["nueva"], "paquete": paquete, "sha256": esperado, "sistema": SISTEMA}
    with open(os.path.join(carpeta, "listo.json"), "w", encoding="utf-8") as f:
        json.dump(listo, f)
    return {**listo, "ruta": ruta}


def _estado_actualizacion():
    with _DESC_LOCK:
        return {"descargando": _DESC["descargando"], "lista": _DESC["lista"], "error": _DESC["error"], "pct": _DESC.get("pct")}


def descargar_en_fondo(info, iniciar=None, pedida=False):
    """Si hay version nueva que se instala sola, la baja una vez en segundo plano (solo la ventana). True si empezo.
    pedida: la persona la pidio, aunque tenga apagada la actualizacion automatica."""
    if not (pedida or actualiza_sola()):
        return False
    if not (ES_VENTANA[0] and info.get("hay") and info.get("puede_instalar") and info.get("nueva")):
        return False
    nueva = info["nueva"]
    with _DESC_LOCK:
        if _DESC["descargando"] or _DESC["intentado"] == nueva:
            return False
        _DESC.update(descargando=True, intentado=nueva, error=None, pct=None)

    def bajar():
        lista, error = False, None
        if not _tomar_cerrojo_act():             # el agente (u otra ventana) la esta tocando: se reintenta despues
            with _DESC_LOCK:
                _DESC.update(descargando=False, intentado=None)
            return
        try:
            listo = _paquete_listo()
            if not (listo and listo["version"] == nueva) or fallo_antes(nueva):
                _descargar_paquete(info)
            lista = True
            anotar(f"actualizacion {nueva} descargada")
        except Exception as e:
            error = str(e) if isinstance(e, (firma.FirmaMala, internet.SinInternet)) else "No se pudo descargar la actualización. Revisa tu internet."
            anotar(f"no se pudo descargar la actualizacion {nueva}: {str(e)[:150]}")
        finally:
            _soltar_cerrojo_act()
        with _DESC_LOCK:
            _DESC.update(descargando=False, lista=lista, error=error)

    (iniciar or (lambda f: threading.Thread(target=f, daemon=True).start()))(bajar)
    return True


def descargar_actualizacion():
    """Boton "Descargar" cuando la actualizacion automatica esta apagada."""
    info = buscar_actualizacion()
    if not (info["hay"] and info["puede_instalar"]):
        raise ValueError("No hay una versión nueva para descargar.")
    descargar_en_fondo(info, pedida=True)
    return 0, "Descargando actualización…"


def info_actualizacion(forzar):
    """/api/actualizacion: lo de buscar_actualizacion + estado de la descarga. "Reintentar" (forzar) vuelve a probar."""
    info = buscar_actualizacion(forzar)
    if forzar:
        with _DESC_LOCK:
            if _DESC["error"] and not _DESC["descargando"]:
                _DESC.update(error=None, intentado=None)
    descargar_en_fondo(info)
    est = _estado_actualizacion()
    publico = {k: v for k, v in info.items() if k != "assets"}
    return {**publico, **est, "sola": actualiza_sola(), "error": info.get("error") or est["error"]}


def instalar_actualizacion(relanzar=None):
    """Baja la version nueva (o usa la ya bajada), comprueba su huella (sha256) y cierra BlockDeck para cambiar los archivos."""
    info = buscar_actualizacion(forzar=True)
    if not info["hay"]:
        raise ValueError("Ya tienes la versión más nueva.")
    if not info["puede_instalar"]:
        raise ValueError("Esta versión se actualiza a mano: descárgala desde la página de BlockDeck.")
    if not _se_puede_escribir():
        raise RuntimeError("BlockDeck está en una carpeta protegida y no se puede actualizar solo. Descarga la versión nueva a mano.")
    if not _tomar_cerrojo_act():
        raise RuntimeError("Ya se está preparando una actualización. Prueba otra vez en unos minutos.")
    try:
        listo = _paquete_listo()
        if not (listo and listo["version"] == info["nueva"]) or fallo_antes(info["nueva"]):
            listo = _descargar_paquete(info)
        return _aplicar_paquete(listo, relanzar)
    except Exception:
        _soltar_cerrojo_act()
        raise


def reiniciar_actualizacion(seccion=None, escondida=False):
    """"Reiniciar para actualizar": aplica el paquete ya bajado y vuelve a abrir la ventana en `seccion`, o solo el icono si iba escondida."""
    if not ES_VENTANA[0]:
        raise ValueError("Esto se hace en tu PC, no en la del servidor.")
    listo = _paquete_listo()
    if not listo or _version_tupla(listo["version"]) <= _version_tupla(VERSION):
        raise ValueError("La actualización todavía no está lista. Prueba en unos minutos.")
    if not _tomar_cerrojo_act():
        raise RuntimeError("Ya se está preparando una actualización. Prueba otra vez en unos minutos.")
    seccion = seccion if isinstance(seccion, str) and SECCION_OK.fullmatch(seccion) else None
    try:
        return _aplicar_paquete(listo, seccion=seccion, escondida=escondida)
    except Exception:
        _soltar_cerrojo_act()
        raise


def aplicar_escondida():
    """Junto al reloj y sin nadie jugando: busca, baja y aplica sola, sin que aparezca ninguna ventana. True si BlockDeck se va a cerrar."""
    if not actualiza_sola():
        return False
    info = info_actualizacion(False)
    if not info["lista"] or not info["nueva"] or fallo_antes(info["nueva"]):
        return False
    try:
        reiniciar_actualizacion(escondida=True)
        return True
    except (ValueError, RuntimeError) as e:          # hay un cambio en curso, o la tiene el agente: la proxima vez
        anotar(f"la actualizacion espera: {str(e)[:150]}")
        return False


def aplicar_al_abrir(escondida=False):
    """Al abrir la ventana: si hay un paquete listo de una version mayor, se aplica (True: hay que salir sin abrir nada)."""
    listo = _paquete_listo()
    carpeta = _carpeta_act()
    if not listo:
        if os.path.isdir(carpeta) and _tomar_cerrojo_act():     # restos de una descarga a medias o vieja
            shutil.rmtree(carpeta, ignore_errors=True)
            _soltar_cerrojo_act()
        return False
    if not actualiza_sola() and _version_tupla(listo["version"]) > _version_tupla(VERSION) and not fallo_antes(listo["version"]):
        with _DESC_LOCK:                  # se queda bajada: se instala con "Reiniciar para actualizar"
            _DESC.update(lista=True, intentado=listo["version"])
        return False
    ya_fallo = fallo_antes(listo["version"])
    if ya_fallo:                          # aviso y sin reintento sola, aunque el cerrojo siga tomado
        anotar(f"la actualizacion a {listo['version']} no se aplico; sigue la {VERSION}")
        with _DESC_LOCK:
            _DESC.update(error=f"No se pudo actualizar. Sigues con la versión {VERSION}.", intentado=listo["version"])
    if _version_tupla(listo["version"]) <= _version_tupla(VERSION) or ya_fallo:
        if _tomar_cerrojo_act():          # se borra solo si nadie mas lo esta usando
            shutil.rmtree(carpeta, ignore_errors=True)
            _soltar_cerrojo_act()
        return False
    if not _se_puede_escribir() or not _tomar_cerrojo_act():
        return False
    try:
        _aplicar_paquete(listo, al_abrir=True, escondida=escondida)
        return True
    except Exception as e:
        _soltar_cerrojo_act()
        anotar(f"no se pudo aplicar la actualizacion al abrir: {str(e)[:150]}")
        return False


def _preparar_windows(listo, relanzar, args_ventana):
    """Descomprime el zip ya verificado y escribe actualizar.ps1. Devuelve la ruta del script."""
    import zipfile
    carpeta = os.path.dirname(listo["ruta"])
    nuevo = os.path.join(carpeta, "nuevo")
    shutil.rmtree(nuevo, ignore_errors=True)
    with zipfile.ZipFile(listo["ruta"]) as z:
        for n in z.namelist():
            destino = os.path.normpath(os.path.join(nuevo, n))
            if not destino.startswith(os.path.normpath(nuevo) + os.sep):
                raise RuntimeError("La actualización llegó dañada. Prueba otra vez más tarde.")
        z.extractall(nuevo)
    raiz_nueva = next((os.path.join(nuevo, d) for d in [""] + os.listdir(nuevo)
                       if os.path.isfile(os.path.join(nuevo, d, "app", "BlockDeck.exe"))), None)
    if not raiz_nueva:
        raise RuntimeError("A la actualización le falta BlockDeck.exe. Prueba otra vez más tarde.")
    exe = os.path.join(BASE, next((n for n in EXES if n.lower() == os.path.basename(sys.executable).lower()), EXES[0]))          # el que ya usaba
    script = os.path.join(carpeta, "actualizar.ps1")
    agente_vivo = relanzar is None and _agente_local() is not None
    with open(script, "w", encoding="utf-8-sig") as f:
        f.write(_script_actualizar(os.getpid(), raiz_nueva, BASE, RAIZ, exe, relanzar if relanzar is not None else args_ventana,
                                   agente_vivo, LOG_F))
    return script


def _aplicar_paquete(listo, relanzar=None, seccion=None, al_abrir=False, escondida=False):
    """Lanza el script que cambia los archivos con el paquete `listo` (ya verificado) y cierra este BlockDeck.
    relanzar: argumentos del agente (None = es la ventana). al_abrir: la ventana aun no se abrio; quien llama sale.
    escondida: vuelve solo el icono junto al reloj.
    El cambio de archivos cierra a la fuerza todo BlockDeck: con un cambio del servidor en curso no se empieza."""
    with diario.operacion():
        return _lanzar_cambio_de_archivos(listo, relanzar, seccion, al_abrir, escondida)


def _lanzar_cambio_de_archivos(listo, relanzar, seccion, al_abrir, escondida=False):
    args_ventana = [JUNTO_AL_RELOJ] if escondida else ["--seccion", seccion] if seccion else []
    guardar(os.path.join(os.path.dirname(listo["ruta"]), "intento.json"), {"desde": VERSION, "hacia": listo["version"]})
    if SISTEMA == "linux":
        return _instalar_linux(listo["ruta"], listo["sha256"], listo["version"], relanzar, args_ventana, al_abrir)
    script = _preparar_windows(listo, relanzar, args_ventana)
    anotar(f"actualizando BlockDeck {VERSION} -> {listo['version']}")
    try:
        w = _winsrv()
        for p in perfil.todos():
            w.parar_guardian(p)           # usan BlockDeck.exe: hay que soltarlo para poder cambiarlo
    except Exception:
        pass
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", script],
                     creationflags=0x00000008 | 0x00000200 | 0x08000000, close_fds=True)
    if not al_abrir:
        _salir_pronto(relanzar)
    return 0, f"Actualizando a la versión {listo['version']}. BlockDeck se cierra y se vuelve a abrir solo."


def _salir_pronto(relanzar):
    def salir():
        despedirse()
        SESION.cerrar()
        if relanzar is None:              # app.lock es de la ventana: el agente no lo borra
            try:
                os.remove(LOCK_F)
            except OSError:
                pass
        os._exit(0)
    threading.Timer(1.5, salir).start()


def _destino_linux():
    """Carpeta que se actualiza: la copia fija (~/.local/share/BlockDeck) si existe; si no, donde corre BlockDeck."""
    import actualizar_linux
    return actualizar_linux.CASA_APP if os.path.isdir(actualizar_linux.CASA_APP) else RAIZ


def _instalar_linux(tar, sha, nueva, relanzar, args_ventana=(), al_abrir=False):
    """Linux: un script sh cambia la carpeta del programa (ver actualizar_linux.py) y esta copia se cierra."""
    import actualizar_linux
    agente = relanzar is not None or _agente_local() is not None    # el agente se reinicia como servicio
    script = os.path.join(os.path.dirname(tar), "actualizar.sh")
    with open(script, "w", encoding="utf-8", newline="\n") as f:
        f.write(actualizar_linux.script(tar, sha, _destino_linux(), relanzar is None, agente, LOG_F, args_ventana))
    anotar(f"actualizando BlockDeck {VERSION} -> {nueva}")
    if not actualizar_linux.lanzar(script):
        anotar("no se pudo iniciar el script de actualizacion")
        raise RuntimeError("No se pudo empezar la actualización. Prueba otra vez más tarde.")
    if not al_abrir:
        _salir_pronto(relanzar)
    return 0, f"Actualizando a la versión {nueva}. BlockDeck se cierra y se vuelve a abrir solo."
