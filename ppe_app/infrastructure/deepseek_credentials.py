"""Store the API key outside the project using the current Windows user's DPAPI."""

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


class _DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _credential_path() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if os.name != "nt" or not local_app_data:
        raise OSError("本机无法使用 Windows 凭据保护。")
    return Path(local_app_data) / "gdryfh" / "deepseek.key"


def _protect_data(data: bytes, *, encrypt: bool) -> bytes:
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = _DataBlob(len(data), buffer)
    output = _DataBlob()

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    operation = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    operation.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    operation.restype = wintypes.BOOL
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise ctypes.WinError(ctypes.get_last_error())

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        kernel32.LocalFree(ctypes.cast(output.data, ctypes.c_void_p))


def load_api_key() -> str | None:
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key
    if os.name != "nt":
        return None
    try:
        encrypted = _credential_path().read_bytes()
    except FileNotFoundError:
        return None
    return _protect_data(encrypted, encrypt=False).decode("utf-8").strip() or None


def save_api_key(key: str) -> None:
    key = key.strip()
    if not key:
        raise ValueError("API Key 不能为空。")

    path = _credential_path()
    encrypted = _protect_data(key.encode("utf-8"), encrypt=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(encrypted)
            output.close()
            temporary.replace(path)
        finally:
            output.close()
            temporary.unlink(missing_ok=True)
