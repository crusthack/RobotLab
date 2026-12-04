"""Flushed terminal progress for one measured training or evaluation phase."""
from pathlib import Path
from time import monotonic


def duration(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:d}h {minutes:02d}m {seconds:02d}s"


class Progress:
    def __init__(self, phase, total):
        self.phase = phase
        self.total = total
        self.start = monotonic()
        print(f"[0/{total}] {phase}", flush=True)

    def show(self, completed, metrics):
        elapsed = monotonic() - self.start
        eta = elapsed * (self.total - completed) / completed
        values = {**metrics, "time/elapsed": duration(elapsed), "time/eta": duration(eta)}
        lines = [f"[{completed}/{self.total}] {self.phase}"]
        for key, value in values.items():
            if isinstance(value, float):
                value = f"{value:.5g}"
            lines.append(f"| {key:<29} | {str(value):>14} |")
        border = "-" * max(map(len, lines[1:]))
        print("\n".join([lines[0], border, *lines[1:], border]), flush=True)


def saved(path, started):
    print(f"Saved: {Path(path).resolve()} | time {duration(monotonic() - started)}", flush=True)
