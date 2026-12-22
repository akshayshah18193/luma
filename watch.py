"""Live folder watching for Windows without extra packages.

One recursive ReadDirectoryChangesW handle per root. Only change notices are read; files are never opened.
Removable and network drives are not watched, because an open handle can block safe removal."""
import ctypes
import os
import threading
from ctypes import wintypes

FILE_LIST_DIRECTORY = 0x0001
SHARE_ALL = 0x7
OPEN_EXISTING = 3
FLAGS = 0x02000000 | 0x40000000          # backup semantics (directories) and overlapped
CHANGES = 0x1 | 0x2 | 0x8 | 0x10         # file name, folder name, size, last write
WAIT_OBJECT_0 = 0
INFINITE = 0xFFFFFFFF
DRIVE_FIXED = 3
BUFFER_WORDS = 16384                     # 64 KB, DWORD aligned
RENAMED_OLD_NAME, RENAMED_NEW_NAME = 4, 5


class OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
                ("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD), ("hEvent", wintypes.HANDLE)]


try:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.CreateEventW.restype = wintypes.HANDLE
    k32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    k32.ReadDirectoryChangesW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, wintypes.BOOL,
                                          wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                          ctypes.POINTER(OVERLAPPED), ctypes.c_void_p]
    k32.WaitForMultipleObjects.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE), wintypes.BOOL,
                                           wintypes.DWORD]
    k32.GetOverlappedResult.argtypes = [wintypes.HANDLE, ctypes.POINTER(OVERLAPPED),
                                        ctypes.POINTER(wintypes.DWORD), wintypes.BOOL]
    k32.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.POINTER(OVERLAPPED)]
    k32.SetEvent.argtypes = [wintypes.HANDLE]
    k32.ResetEvent.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    available = True
except (AttributeError, OSError):
    available = False

INVALID = wintypes.HANDLE(-1).value


IOCTL_STORAGE_QUERY_PROPERTY = 0x2D1400
EXTERNAL_BUSES = {4, 7, 12, 13}          # 1394, USB, SD and MMC: external SSDs often report as fixed drives
_bus_cache = {}


def bus_type(drive):
    """Storage bus of a drive letter such as "D:", or None when Windows does not say."""
    if drive in _bus_cache:
        return _bus_cache[drive]
    bus = None
    handle = k32.CreateFileW("\\\\.\\" + drive, 0, SHARE_ALL, None, OPEN_EXISTING, 0, None)
    if handle and handle != INVALID:
        try:
            query = (ctypes.c_ubyte * 12)()             # StorageDeviceProperty, PropertyStandardQuery
            out = (ctypes.c_ubyte * 1024)()
            got = wintypes.DWORD()
            if k32.DeviceIoControl(handle, IOCTL_STORAGE_QUERY_PROPERTY, query, ctypes.sizeof(query), out,
                                   ctypes.sizeof(out), ctypes.byref(got), None) and got.value >= 32:
                bus = int.from_bytes(bytes(out[28:32]), "little")
        finally:
            k32.CloseHandle(handle)
    _bus_cache[drive] = bus
    return bus


def watchable(root):
    """Internal fixed drives only. A handle on a USB drive would block Safely Remove."""
    if not available or root.startswith("\\\\"):
        return False
    drive = os.path.splitdrive(root)[0]
    if not drive or k32.GetDriveTypeW(drive + "\\") != DRIVE_FIXED:
        return False
    return bus_type(drive) not in EXTERNAL_BUSES


def parse(buffer, size):
    """(action, relative name) pairs from a FILE_NOTIFY_INFORMATION chain."""
    raw = ctypes.string_at(ctypes.addressof(buffer), size)
    names, offset = [], 0
    while offset + 12 <= size:
        step, action, length = int.from_bytes(raw[offset:offset + 4], "little"), \
            int.from_bytes(raw[offset + 4:offset + 8], "little"), int.from_bytes(raw[offset + 8:offset + 12], "little")
        names.append((action, raw[offset + 12:offset + 12 + length].decode("utf-16-le", "replace")))
        if not step:
            break
        offset += step
    return names


class Watcher:
    """Calls changed(path) for every notice under root, or overflow(root) when Windows dropped notices.

    renamed(old path, new path), when given, also hears each rename Windows reports for a file or folder."""

    def __init__(self, root, changed, overflow, renamed=None):
        self.root = root
        self.changed = changed
        self.overflow = overflow
        self.renamed = renamed
        self.stop_event = k32.CreateEventW(None, True, False, None)
        self.ready = threading.Event()
        self.ok = False
        self.thread = threading.Thread(target=self.run, name="watch", daemon=True)
        self.thread.start()
        self.ready.wait(3)

    def run(self):
        handle = k32.CreateFileW(self.root, FILE_LIST_DIRECTORY, SHARE_ALL, None, OPEN_EXISTING, FLAGS, None)
        if not handle or handle == INVALID:
            self.ready.set()
            return
        done = k32.CreateEventW(None, True, False, None)
        overlapped = OVERLAPPED()
        overlapped.hEvent = done
        buffer = (wintypes.DWORD * BUFFER_WORDS)()
        size = wintypes.DWORD()
        waits = (wintypes.HANDLE * 2)(done, self.stop_event)
        old = None                                       # old half of a rename, which may end one buffer
        self.ok = True
        self.ready.set()
        try:
            while True:
                k32.ResetEvent(done)
                if not k32.ReadDirectoryChangesW(handle, buffer, ctypes.sizeof(buffer), True, CHANGES, None,
                                                 ctypes.byref(overlapped), None):
                    break                                    # folder removed or drive gone
                which = k32.WaitForMultipleObjects(2, waits, False, INFINITE)
                if which != WAIT_OBJECT_0:
                    k32.CancelIoEx(handle, ctypes.byref(overlapped))
                    k32.GetOverlappedResult(handle, ctypes.byref(overlapped), ctypes.byref(size), True)
                    break
                if not k32.GetOverlappedResult(handle, ctypes.byref(overlapped), ctypes.byref(size), False):
                    break
                if size.value == 0:
                    self.overflow(self.root)
                    continue
                for action, name in parse(buffer, size.value):
                    path = os.path.join(self.root, name)
                    self.changed(path)
                    if action == RENAMED_OLD_NAME:
                        old = path
                    elif action == RENAMED_NEW_NAME:
                        if old and self.renamed:
                            self.renamed(old, path)
                        old = None
        finally:
            self.ok = False
            k32.CloseHandle(handle)
            k32.CloseHandle(done)

    def stop(self):
        k32.SetEvent(self.stop_event)
        self.thread.join(3)
        if not self.thread.is_alive():
            k32.CloseHandle(self.stop_event)
