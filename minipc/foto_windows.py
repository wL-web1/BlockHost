"""Todos los programas abiertos en Windows, con una sola pregunta.

psutil lee uno por uno, y para el estado, los hilos o lo que es de otro usuario Windows le arma cada vez la lista entera:
con 270 programas eran 4 s de procesador en cada vuelta de Rendimiento. Aqui se pide esa lista una vez (unos 10 ms)."""
import ctypes
import struct
import sys
from collections import namedtuple

Cpu = namedtuple("Cpu", ("user", "system"))
Memoria = namedtuple("Memoria", ("rss", "vms"))
Disco = namedtuple("Disco", ("read_bytes", "write_bytes"))

_LISTA_DE_PROGRAMAS, _NO_CABE = 5, 0xC0000004
_HILOS, _HILO = 256, 80          # donde empiezan los hilos de cada programa y cuanto mide cada uno (Windows de 64 bits)
_ESPERANDO, _SUSPENDIDO = 5, 5
_INTENTOS, _SEGUNDO = 5, 1e7          # Windows cuenta el tiempo de a 100 ns


def _lista():
    """La respuesta de Windows tal cual, o b"" si no la dio."""
    if sys.platform != "win32" or struct.calcsize("P") != 8:
        return b""
    pedir = ctypes.WinDLL("ntdll").NtQuerySystemInformation
    pedir.argtypes, pedir.restype = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)], ctypes.c_ulong
    cabe = 1 << 20
    for _ in range(_INTENTOS):
        caja, usado = ctypes.create_string_buffer(cabe), ctypes.c_ulong()
        r = pedir(_LISTA_DE_PROGRAMAS, caja, cabe, ctypes.byref(usado))
        if r == 0:
            return caja.raw[:usado.value]
        if r != _NO_CABE:
            break
        cabe = max(cabe, usado.value) + (1 << 18)          # entre una pregunta y otra se pudo abrir algo
    return b""


def _pausado(b, i, hilos):
    """Pausado es que todos sus hilos esten suspendidos."""
    return hilos > 0 and all(struct.unpack_from("<II", b, i + _HILOS + n * _HILO + 68) == (_ESPERANDO, _SUSPENDIDO) for n in range(hilos))


def foto():
    """{pid: lo que psutil daria con esos nombres}. Vacio si Windows no contesto: se sigue con psutil."""
    b, i, todos = _lista(), 0, {}
    while i + _HILOS <= len(b):
        sigue, hilos = struct.unpack_from("<II", b, i)
        usuario, sistema = struct.unpack_from("<qq", b, i + 40)
        pid, padre, abiertos = struct.unpack_from("<QQI", b, i + 80)
        todos[pid] = {"ppid": padre, "num_threads": hilos, "num_handles": abiertos, "status": "stopped" if _pausado(b, i, hilos) else "running",
                      "cpu_times": Cpu(usuario / _SEGUNDO, sistema / _SEGUNDO),
                      "memory_info": Memoria(struct.unpack_from("<Q", b, i + 144)[0], struct.unpack_from("<Q", b, i + 184)[0]),
                      "io_counters": Disco(*struct.unpack_from("<QQ", b, i + 232))}
        if not sigue:
            break
        i += sigue
    return todos
