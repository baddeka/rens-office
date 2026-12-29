"""Windows jobs. A job holds a program and everything that program starts, and ends them together.

Windows closes a job when the program that made it ends, however that happens, so nothing in it can
outlive this program. Processes there know nothing of groups or sessions, which do this elsewhere.
"""

from __future__ import annotations

import ctypes
import subprocess
import threading
from ctypes import wintypes

KILL_ON_JOB_CLOSE = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
EXTENDED_LIMITS = 9  # JobObjectExtendedLimitInformation


class _BasicLimits(ctypes.Structure):  # JOBOBJECT_BASIC_LIMIT_INFORMATION
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


_kernel32 = ctypes.WinDLL("kernel32")
_kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
_kernel32.CreateJobObjectW.restype = wintypes.HANDLE
_kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
_kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class Job:
    def __init__(self, proc: subprocess.Popen) -> None:
        self._pid = proc.pid
        self._handle = _kernel32.CreateJobObjectW(None, None)
        limits = _ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = KILL_ON_JOB_CLOSE
        _kernel32.SetInformationJobObject(self._handle, EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits))
        # Fails for a program that has ended already, and for one a stricter job will not share.
        self._holds = bool(_kernel32.AssignProcessToJobObject(self._handle, int(proc._handle)))
        self._lock = threading.Lock()

    def end(self) -> None:
        """Ends the program and all it has started."""
        with self._lock:
            if self._handle is None:
                return
            if self._holds:
                _kernel32.TerminateJobObject(self._handle, 1)
            else:
                # Follows the tree down from the program, so it misses what an ended one left behind.
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self._pid)], capture_output=True, check=False)

    def close(self) -> None:
        """Ends what is left in the job, once the program has ended."""
        with self._lock:
            handle, self._handle = self._handle, None  # its number may soon be another job's
            if handle is not None:
                _kernel32.CloseHandle(handle)
