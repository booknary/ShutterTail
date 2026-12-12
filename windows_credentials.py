"""Keep the desktop API key in the current user's Windows Credential Manager."""
import ctypes
from ctypes import wintypes
import os


class CredentialError(RuntimeError):
    pass


class _Credential(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR),
    ]


class WindowsCredentialStore:
    def __init__(self, target="ShutterTail/Dongniao/APIKey"):
        self.target = target

    @staticmethod
    def _api():
        if os.name != "nt":
            raise CredentialError("长期保存密钥需要 Windows 凭据管理器")
        api = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
        api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                 ctypes.POINTER(ctypes.POINTER(_Credential))]
        api.CredReadW.restype = wintypes.BOOL
        api.CredWriteW.argtypes = [ctypes.POINTER(_Credential), wintypes.DWORD]
        api.CredWriteW.restype = wintypes.BOOL
        api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        api.CredDeleteW.restype = wintypes.BOOL
        api.CredFree.argtypes = [ctypes.c_void_p]
        api.CredFree.restype = None
        return api

    @staticmethod
    def _error(action):
        return CredentialError(f"{action} Windows 保存的 API key 失败（错误 {ctypes.get_last_error()}）")

    def load(self):
        api = self._api()
        pointer = ctypes.POINTER(_Credential)()
        if not api.CredReadW(self.target, 1, 0, ctypes.byref(pointer)):
            if ctypes.get_last_error() == 1168:  # ERROR_NOT_FOUND
                return ""
            raise self._error("读取")
        try:
            item = pointer.contents
            try:
                return ctypes.string_at(item.CredentialBlob, item.CredentialBlobSize).decode("utf-8")
            except UnicodeDecodeError:
                raise CredentialError("已保存的密钥格式无效，请重新输入并保存") from None
        finally:
            api.CredFree(pointer)

    def save(self, value):
        data = value.encode("utf-8")
        if not data or len(data) > 2560 or any(c in value for c in "\r\n\0"):
            raise CredentialError("API key 为空、过长或包含无效换行，请重新输入")
        api = self._api()
        buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        # GENERIC + LOCAL_MACHINE persists for this user on this computer, not other accounts.
        item = _Credential(Type=1, TargetName=self.target, Comment="羽迹 · 懂鸟识别",
                           CredentialBlobSize=len(data), CredentialBlob=buffer, Persist=2)
        try:
            if not api.CredWriteW(ctypes.byref(item), 0):
                raise self._error("保存")
        finally:
            ctypes.memset(buffer, 0, len(data))

    def clear(self):
        api = self._api()
        if not api.CredDeleteW(self.target, 1, 0) and ctypes.get_last_error() != 1168:
            raise self._error("清除")
