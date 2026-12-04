import logging
from collections.abc import Callable, Iterable, Iterator
from itertools import islice
from pathlib import Path

from cnrc.models import normalize_rc, validate

log = logging.getLogger(__name__)

Saver = Callable[[list[dict]], None]


class Checkpoint:
    """Remembers the last fully processed record position so a job can resume."""

    def __init__(self, path: Path):
        self.path = path

    def load(self) -> int:
        return int(self.path.read_text()) if self.path.exists() else 0

    def save(self, position: int) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(str(position))

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)


def _batches(records: Iterable, size: int) -> Iterator[list]:
    it = iter(records)
    while batch := list(islice(it, size)):
        yield batch


def run(records: Iterable[tuple[int, dict]], save: Saver, checkpoint: Checkpoint, batch_size: int = 500) -> tuple[int, int]:
    """Validate and save (position, company) records in batches. Returns (saved, failed)."""
    start = checkpoint.load()
    if start:
        log.info("Resuming after record %d", start)
    saved = failed = 0

    for batch in _batches(((p, c) for p, c in records if p > start), batch_size):
        valid: dict[str, tuple[int, dict]] = {}
        for pos, company in batch:
            if reason := validate(company):
                log.warning("Record %d skipped: %s", pos, reason)
                failed += 1
            else:
                # Same RC twice in one batch would break the upsert; keep the last one.
                valid[normalize_rc(company["rc_number"])] = (pos, company)

        try:
            if valid:
                save([c for _, c in valid.values()])
            saved += len(valid)
        except Exception:
            log.exception("Batch failed, retrying records one by one")
            for pos, company in valid.values():
                try:
                    save([company])
                    saved += 1
                except Exception as exc:
                    log.error("Record %d (%s) failed: %s", pos, company.get("rc_number"), exc)
                    failed += 1

        checkpoint.save(batch[-1][0])
        log.info("Processed up to record %d (saved %d, failed %d)", batch[-1][0], saved, failed)

    checkpoint.clear()
    return saved, failed
