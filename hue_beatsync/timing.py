import ctypes
import sys
from collections.abc import Iterator
from contextlib import contextmanager

_TIMER_PERIOD_MS = 1
_TIMERR_NOERROR = 0


@contextmanager
def fine_timer() -> Iterator[None]:
    if sys.platform != "win32":
        yield
        return

    winmm = ctypes.WinDLL("winmm")
    if winmm.timeBeginPeriod(_TIMER_PERIOD_MS) != _TIMERR_NOERROR:
        yield
        return
    try:
        yield
    finally:
        winmm.timeEndPeriod(_TIMER_PERIOD_MS)
