"""Control de red de la aplicación.

* La aplicación NUNCA usa la red salvo para descargar modelos cuando el usuario lo pide.
* En «modo sin conexión» se bloquea a nivel de socket cualquier conexión que no sea local
  (127.0.0.1 / ::1), de modo que ninguna biblioteca pueda conectarse a Internet aunque lo intente.
* Se desactivan explícitamente las conexiones de huggingface_hub y de telemetría de bibliotecas.
"""
from __future__ import annotations

import ipaddress
import os
import socket
import threading

# Ninguna biblioteca debe intentar descargar ni enviar telemetría.
for _k, _v in {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1",
    "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
    "DO_NOT_TRACK": "1",
}.items():
    os.environ[_k] = _v


class RedBloqueada(OSError):
    """Se intentó usar la red con el modo sin conexión activado."""


_lock = threading.Lock()
_sin_conexion = True
_connect_original = socket.socket.connect
_connect_ex_original = socket.socket.connect_ex
_getaddrinfo_original = socket.getaddrinfo


def _es_local(host) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode(errors="ignore")
    host = str(host)
    if host in ("localhost", ""):
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


def _direccion(addr):
    if isinstance(addr, tuple) and addr:
        return addr[0]
    return None  # sockets AF_UNIX u otros: locales


def _connect(self, addr):
    if _sin_conexion and self.family in (socket.AF_INET, socket.AF_INET6) and not _es_local(_direccion(addr)):
        raise RedBloqueada("Modo sin conexión: conexión de red bloqueada por la aplicación.")
    return _connect_original(self, addr)


def _connect_ex(self, addr):
    if _sin_conexion and self.family in (socket.AF_INET, socket.AF_INET6) and not _es_local(_direccion(addr)):
        raise RedBloqueada("Modo sin conexión: conexión de red bloqueada por la aplicación.")
    return _connect_ex_original(self, addr)


def _getaddrinfo(host, *args, **kwargs):
    if _sin_conexion and not _es_local(host):
        raise RedBloqueada("Modo sin conexión: resolución DNS bloqueada por la aplicación.")
    return _getaddrinfo_original(host, *args, **kwargs)


socket.socket.connect = _connect
socket.socket.connect_ex = _connect_ex
socket.getaddrinfo = _getaddrinfo


def establecer_sin_conexion(valor: bool) -> None:
    global _sin_conexion
    with _lock:
        _sin_conexion = bool(valor)


def sin_conexion() -> bool:
    return _sin_conexion


def exigir_red() -> None:
    if _sin_conexion:
        raise RedBloqueada(
            "El modo sin conexión está activado. Desactívalo para descargar modelos.")
