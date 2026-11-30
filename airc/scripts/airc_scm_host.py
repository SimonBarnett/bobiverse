"""AIRC-HIDE-02 / FR #9130: in-process Windows SCM host for airc.exe (no NSSM)."""
from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes
from typing import Callable

if sys.platform != "win32":
    _advapi32 = None
else:
    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

SERVICE_WIN32_OWN_PROCESS = 0x00000010
SERVICE_RUNNING = 0x00000004
SERVICE_STOPPED = 0x00000001
SERVICE_STOP_PENDING = 0x00000003
SERVICE_STOP = 0x00000001
SERVICE_ACCEPT_STOP = 0x00000001
SERVICE_ACCEPT_SHUTDOWN = 0x00000004
ERROR_FAILED_SERVICE_CONTROLLER_CONNECT = 1063

_Handler = ctypes.WINFUNCTYPE(
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.DWORD,
)
_ServiceMain = ctypes.WINFUNCTYPE(None, wintypes.DWORD, ctypes.POINTER(ctypes.c_wchar_p))


class SERVICE_STATUS(ctypes.Structure):
    _fields_ = [
        ("dwServiceType", wintypes.DWORD),
        ("dwCurrentState", wintypes.DWORD),
        ("dwControlsAccepted", wintypes.DWORD),
        ("dwWin32ExitCode", wintypes.DWORD),
        ("dwServiceSpecificExitCode", wintypes.DWORD),
        ("dwCheckPoint", wintypes.DWORD),
        ("dwWaitHint", wintypes.DWORD),
    ]


class SERVICE_TABLE_ENTRY(ctypes.Structure):
    _fields_ = [
        ("lpServiceName", wintypes.LPWSTR),
        ("lpServiceProc", _ServiceMain),
    ]


def _service_table_sentinel(row: SERVICE_TABLE_ENTRY) -> None:
    """Terminate a SERVICE_TABLE_ENTRY array (NULL name and proc pointers)."""
    row.lpServiceName = None
    # ctypes rejects bare None on WINFUNCTYPE fields (FR #10902 / #10903).
    row.lpServiceProc = ctypes.cast(None, _ServiceMain)
def _set_service_status(handle, state: int, controls: int = 0, exit_code: int = 0) -> None:
    if not _advapi32 or not handle:
        return
    status = SERVICE_STATUS()
    status.dwServiceType = SERVICE_WIN32_OWN_PROCESS
    status.dwCurrentState = state
    status.dwControlsAccepted = controls
    status.dwWin32ExitCode = exit_code
    status.dwServiceSpecificExitCode = 0
    status.dwCheckPoint = 0
    status.dwWaitHint = 3000
    if not _advapi32.SetServiceStatus(handle, ctypes.byref(status)):
        pass


def try_run_as_windows_service(
    run: Callable[[threading.Event], int],
    service_name: str = "Airc",
) -> bool:
    """If the process was started by SCM, run *run(scm_stop)* and return True. Else False."""
    if sys.platform != "win32" or not _advapi32:
        return False

    status_handle = ctypes.c_void_p(None)
    scm_stop = threading.Event()
    finished = threading.Event()
    exit_code: list[int] = [0]
    run_holder: list[Callable[[threading.Event], int] | None] = [run]

    @_Handler
    def handler(control: int, _event_type: int, _event_data, _context: int) -> wintypes.DWORD:
        if control in (SERVICE_STOP, 0x00000005):  # SERVICE_CONTROL_SHUTDOWN = 5
            _set_service_status(status_handle, SERVICE_STOP_PENDING, 0)
            scm_stop.set()
        return 0

    def service_main(_argc: int, _argv) -> None:
        h = _advapi32.RegisterServiceCtrlHandlerW(service_name, handler)
        status_handle.value = h
        if not h:
            return
        _set_service_status(h, SERVICE_STOPPED, 0)
        _set_service_status(
            h,
            SERVICE_RUNNING,
            SERVICE_ACCEPT_STOP | SERVICE_ACCEPT_SHUTDOWN,
        )

        def worker() -> None:
            try:
                fn = run_holder[0]
                exit_code[0] = int(fn(scm_stop)) if fn else 0
            except Exception:
                exit_code[0] = 1
            finally:
                finished.set()

        thread = threading.Thread(target=worker, name="airc-service-main", daemon=True)
        thread.start()
        finished.wait()
        thread.join(timeout=120)
        _set_service_status(h, SERVICE_STOPPED, 0, exit_code[0])

    main_fn = _ServiceMain(service_main)
    table = (SERVICE_TABLE_ENTRY * 2)()
    table[0].lpServiceName = service_name
    table[0].lpServiceProc = main_fn
    _service_table_sentinel(table[1])

    if not _advapi32.StartServiceCtrlDispatcherW(ctypes.byref(table[0])):
        err = ctypes.get_last_error()
        if err == ERROR_FAILED_SERVICE_CONTROLLER_CONNECT:
            return False
        return False
    return True


def selftest() -> int:
    if sys.platform != "win32":
        return 0
    assert try_run_as_windows_service(lambda _e: 0) is False
    return 0