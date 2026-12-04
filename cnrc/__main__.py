import argparse
import logging
import os
from datetime import datetime, timezone
from itertools import islice
from pathlib import Path

from cnrc import db, pipeline
from cnrc.sources import csv_export, sidjilcom

RESULTS = Path("results/companies.csv")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="cnrc", description="Load CNRC company data into Derham's PostgreSQL")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db", help="create the companies table if missing")
    imp = sub.add_parser("import-csv", help="import an authorized CNRC CSV export")
    imp.add_argument("file", type=Path)
    imp.add_argument("--source-url", help="URL the export came from, used when a row has none")
    imp.add_argument("--batch-size", type=int, default=500)
    imp.add_argument("--limit", type=int, default=25, help="max rows to read from the file (default 25)")
    imp.add_argument("--restart", action="store_true", help="ignore the checkpoint and start from the first row")
    exp = sub.add_parser("export", help="write all companies to a CSV file")
    exp.add_argument("--out", type=Path, default=RESULTS)
    web = sub.add_parser("scrape", help="fetch companies from the SIDJILCOM directory with your CNRC account")
    web.add_argument("--date", required=True, help="registration day to search, YYYY-MM-DD")
    web.add_argument("--limit", type=int, default=25, help="max companies to fetch (default 25)")
    web.add_argument("--delay", type=float, default=3.0, help="seconds between requests (default 3)")
    web.add_argument("--restart", action="store_true", help="ignore the checkpoint and start from the first result")
    args = parser.parse_args()

    # No DATABASE_URL: proof-of-concept mode, `scrape` writes straight to results/companies.csv.
    engine = db.get_engine() if os.getenv("DATABASE_URL") or args.command != "scrape" else None
    if args.command == "init-db":
        db.init_schema(engine)
        logging.info("Schema ready")
        return
    if args.command == "export":
        logging.info("Exported %d companies to %s", db.export_csv(engine, args.out), args.out)
        return

    if args.command == "scrape":
        client = sidjilcom.Client(args.delay)
        client.login()
        records = islice(client.search(args.date), args.limit)
        checkpoint = pipeline.Checkpoint(Path(f"data/.cnrc_checkpoint.scrape-{args.date}"))
        batch_size = 500
    else:
        records = islice(csv_export.read(args.file, args.source_url), args.limit)
        checkpoint = pipeline.Checkpoint(args.file.with_name(f".cnrc_checkpoint.{args.file.name}"))
        batch_size = args.batch_size
    if args.restart or engine is None:  # without a database, earlier results aren't kept, so never resume
        checkpoint.clear()
    found: list[dict] = []
    save = found.extend if engine is None else (lambda batch: db.save_companies(engine, batch))
    saved, failed = pipeline.run(records, save, checkpoint, batch_size)
    logging.info("Done: %d saved, %d failed", saved, failed)
    if engine is None:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        count = db.write_csv([{**c, "scraped_at": now} for c in found], RESULTS)
    else:
        count = db.export_csv(engine, RESULTS)
    logging.info("Wrote %d companies to %s", count, RESULTS)


if __name__ == "__main__":
    main()
