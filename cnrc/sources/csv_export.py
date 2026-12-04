"""Import an authorized CNRC CSV export. Column headers must match cnrc.models.FIELDS."""
import csv
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y")


def parse_date(value: str | None) -> date | None:
    if not value or not value.strip():
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Unrecognized date: {value!r}")


def read(path: Path, default_source_url: str | None = None) -> Iterator[tuple[int, dict]]:
    """Yield (row_number, company) pairs. Bad rows yield an empty dict so the pipeline logs them."""
    with path.open(newline="", encoding="utf-8-sig") as f:
        for n, row in enumerate(csv.DictReader(f), start=1):
            company = {k: (v.strip() or None) if isinstance(v, str) else v for k, v in row.items() if k}
            try:
                company["registration_date"] = parse_date(company.get("registration_date"))
            except ValueError:
                company["registration_date"] = None  # never invent a date; keep the rest of the record
            company["activities"] = [a.strip() for a in (company.get("activities") or "").split(";") if a.strip()]
            company["source_url"] = company.get("source_url") or default_source_url
            yield n, company
