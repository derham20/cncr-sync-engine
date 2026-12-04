import argparse
import logging
from itertools import islice
from pathlib import Path

from cnrc import db, pipeline
from cnrc.sources import csv_export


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
    args = parser.parse_args()

    engine = db.get_engine()
    if args.command == "init-db":
        db.init_schema(engine)
        logging.info("Schema ready")
        return

    checkpoint = pipeline.Checkpoint(args.file.with_name(f".cnrc_checkpoint.{args.file.name}"))
    if args.restart:
        checkpoint.clear()
    saved, failed = pipeline.run(
        islice(csv_export.read(args.file, args.source_url), args.limit),
        lambda batch: db.save_companies(engine, batch),
        checkpoint,
        args.batch_size,
    )
    logging.info("Done: %d saved, %d failed", saved, failed)


if __name__ == "__main__":
    main()
