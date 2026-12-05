from collections.abc import Callable
from types import TracebackType
from typing import Protocol, Self

import numpy as np

type BlockListener = Callable[[np.ndarray, float], None]


class AudioCapture(Protocol):
    """A source that pushes mono audio blocks to a configured listener."""

    @property
    def samplerate(self) -> int:
        """The rate of the captured audio in samples per second."""

    @property
    def latency(self) -> float:
        """Estimated time from the input signal to the listener, in seconds."""

    @property
    def dropouts(self) -> int:
        """The running count of reported input overflows."""

    @property
    def failure(self) -> BaseException | None:
        """An error handed off by the capture callback to its consumer."""

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...

    def start(self) -> Self:
        """Open the input and start delivering blocks to the listener."""

    def stop(self) -> None:
        """Stop delivery and release the input device."""
