from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from .metrics import Score, score
from .recording import Recording
from .replay import ReplaySettings, replay
from .timeline import Timeline, Window, draw_timeline


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplayJob:
    name: str
    load: Callable[[], Recording]
    settings: ReplaySettings
    latency: float
    plots: Path | None = None
    window: Window | None = None

    def __call__(self) -> Score:
        recording = self.load()
        result = replay(recording, self.settings)
        item = score(result, recording, latency=self.latency)
        if self.plots is not None:
            timeline = Timeline(
                title=f"{self.name} / {self.settings.mode}",
                recording=recording,
                result=result,
                latency=self.latency,
                score=item,
                window=self.window,
            )
            draw_timeline(timeline, self.plots / f"{self.name}.png")
        return item


def run_jobs(jobs: Sequence[ReplayJob], *, workers: int | None) -> list[Score]:
    if workers == 1:
        return [job() for job in jobs]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(job) for job in jobs]
        return [future.result() for future in futures]
