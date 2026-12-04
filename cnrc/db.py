import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from cnrc.config import require
from cnrc.models import FIELDS, normalize_rc

UPSERT = text("""
    INSERT INTO companies (
        company_name, rc_number, normalized_rc_number, legal_form, nif, nis,
        wilaya, address, activities, registration_date, company_status,
        source, source_url, scraped_at
    ) VALUES (
        :company_name, :rc_number, :normalized_rc_number, :legal_form, :nif, :nis,
        :wilaya, :address, CAST(:activities AS jsonb), :registration_date, :company_status,
        'CNRC', :source_url, :scraped_at
    )
    ON CONFLICT (normalized_rc_number) WHERE normalized_rc_number IS NOT NULL
    DO UPDATE SET
        company_name = EXCLUDED.company_name,
        rc_number = EXCLUDED.rc_number,
        legal_form = EXCLUDED.legal_form,
        nif = EXCLUDED.nif,
        nis = EXCLUDED.nis,
        wilaya = EXCLUDED.wilaya,
        address = EXCLUDED.address,
        activities = EXCLUDED.activities,
        registration_date = EXCLUDED.registration_date,
        company_status = EXCLUDED.company_status,
        source_url = EXCLUDED.source_url,
        scraped_at = EXCLUDED.scraped_at
""")


def get_engine() -> Engine:
    return create_engine(require("DATABASE_URL"), pool_pre_ping=True)


def init_schema(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.exec_driver_sql((Path(__file__).parent / "schema.sql").read_text())


def save_companies(engine: Engine, companies: list[dict]) -> None:
    """Upsert a batch in one transaction."""
    now = datetime.now(timezone.utc)
    rows = [
        {
            **{f: c.get(f) for f in FIELDS},
            "normalized_rc_number": normalize_rc(c.get("rc_number")),
            "activities": json.dumps(c.get("activities") or [], ensure_ascii=False),
            "scraped_at": now,
        }
        for c in companies
    ]
    with engine.begin() as conn:
        conn.execute(UPSERT, rows)


EXPORT_COLUMNS = (
    "company_name", "rc_number", "legal_form", "nif", "nis", "wilaya", "address",
    "activities", "registration_date", "company_status", "source", "source_url", "scraped_at",
)


def export_csv(engine: Engine, path: Path) -> int:
    """Write every company in the database to a CSV. Returns the row count."""
    with engine.connect() as conn:
        rows = conn.execute(text(f"SELECT {', '.join(EXPORT_COLUMNS)} FROM companies ORDER BY rc_number")).mappings().all()
    return write_csv([dict(r) for r in rows], path)


def write_csv(companies: list[dict], path: Path) -> int:
    """UTF-8 with BOM so Excel shows French accents and Arabic correctly. Returns the row count."""
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(EXPORT_COLUMNS)
        for c in sorted(companies, key=lambda c: c.get("rc_number") or ""):
            row = {"source": "CNRC", **c}
            w.writerow(["; ".join(v) if isinstance(v, list) else v for v in (row.get(k) for k in EXPORT_COLUMNS)])
    return len(companies)
