from dataclasses import dataclass
from importlib import import_module
from types import TracebackType
from typing import Any, Self

import numpy as np

from hue_beatsync.errors import AudioInputError, InvalidSettingError

from .ports import BlockListener

_DEFAULT_BLOCK_SIZE = 512


@dataclass(frozen=True, slots=True)
class AudioDevice:
    index: int
    name: str
    samplerate: int
    channels: int
    host_api: str

    def __str__(self) -> str:
        return f"[{self.index}] {self.name} ({self.host_api}, {self.samplerate} Hz)"


def resolve_device(wanted: int | str | None = None) -> AudioDevice:
    devices = input_devices()
    if not devices:
        raise AudioInputError("No audio input device found")

    if wanted is None:
        default = _load_sounddevice().default.device[0]
        return next(
            (device for device in devices if device.index == default), devices[0]
        )

    if isinstance(wanted, str) and wanted.isdigit():
        wanted = int(wanted)

    if isinstance(wanted, int):
        match = next((device for device in devices if device.index == wanted), None)
    else:
        needle = wanted.casefold()
        match = next(
            (device for device in devices if needle in device.name.casefold()), None
        )

    if match is None:
        listing = "\n  ".join(str(device) for device in devices)
        raise AudioInputError(
            f"No input device matches {wanted!r}. Available:\n  {listing}"
        )
    return match


def input_devices() -> list[AudioDevice]:
    sd = _load_sounddevice()
    host_apis = sd.query_hostapis()
    return [
        AudioDevice(
            index=index,
            name=device["name"].strip(),
            samplerate=round(device["default_samplerate"]),
            channels=device["max_input_channels"],
            host_api=host_apis[device["hostapi"]]["name"],
        )
        for index, device in enumerate(sd.query_devices())
        if device["max_input_channels"] > 0
    ]


class SoundDeviceCapture:
    def __init__(
        self,
        device: AudioDevice,
        listener: BlockListener,
        block_size: int = _DEFAULT_BLOCK_SIZE,
        *,
        exclusive: bool = False,
        gain: float = 1.0,
    ) -> None:
        _validate_capture_options(device, block_size, exclusive=exclusive, gain=gain)
        self.device = device
        self.block_size = block_size
        self.exclusive = exclusive
        self.gain = gain
        self._listener = listener
        self._stream: Any | None = None
        self._failure: BaseException | None = None
        self._dropouts = 0

    @property
    def samplerate(self) -> int:
        return self.device.samplerate

    @property
    def latency(self) -> float:
        if self._stream is None:
            return self.block_size / self.samplerate
        return self._stream.latency + self.block_size / self.samplerate

    @property
    def dropouts(self) -> int:
        return self._dropouts

    @property
    def failure(self) -> BaseException | None:
        return self._failure

    def __enter__(self) -> Self:
        return self.start()

    def start(self) -> Self:
        sd = _load_sounddevice()
        extra = sd.WasapiSettings(exclusive=True) if self.exclusive else None
        self._stream = sd.InputStream(
            device=self.device.index,
            channels=min(self.device.channels, 2),
            samplerate=self.samplerate,
            blocksize=self.block_size,
            dtype="float32",
            latency="low",
            extra_settings=extra,
            callback=lambda indata, frames, _time, status: self._on_block(
                indata, frames, status
            ),
        )
        self._stream.start()
        return self

    def stop(self) -> None:
        if self._stream is None:
            return
        self._stream.stop()
        self._stream.close()
        self._stream = None

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.stop()

    def _on_block(self, indata: np.ndarray, frames: int, status: Any) -> None:
        if status.input_overflow:
            self._dropouts += 1

        mono = indata.mean(axis=1, dtype=np.float32)
        if self.gain != 1.0:
            mono = np.clip(mono * self.gain, -1.0, 1.0, out=mono)
        try:
            self._listener(mono, frames / self.samplerate)
        except Exception as error:  # noqa: BLE001 -- PortAudio drops callback errors.
            self._failure = error


def _validate_capture_options(
    device: AudioDevice, block_size: int, *, exclusive: bool, gain: float
) -> None:
    if block_size <= 0:
        raise InvalidSettingError("block_size must be positive")
    if exclusive and "WASAPI" not in device.host_api:
        raise InvalidSettingError(
            f"Exclusive mode needs a WASAPI device, {device.name!r} is "
            f"{device.host_api}."
        )
    if gain <= 0.0:
        raise InvalidSettingError(f"gain must be positive, got {gain}")


def _load_sounddevice() -> Any:
    try:
        return import_module("sounddevice")
    except ModuleNotFoundError as error:
        if error.name != "sounddevice":
            raise
        raise AudioInputError(
            "The sounddevice backend requires the optional 'sounddevice' extra. "
            "Install it with 'pip install hue-beatsync[sounddevice]'."
        ) from error
