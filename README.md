# cncr-sync-engine

Loads Algerian company records from CNRC/SIDJILCOM into Derham's PostgreSQL. Records are deduplicated on the normalized RC number.

## Setup

```bash
uv sync
cp .env.example .env   # fill in DATABASE_URL (CNRC credentials are only for a future web adapter)
uv run python -m cnrc init-db   # creates `companies` if missing
```

## Import an authorized CNRC CSV export

Column headers must match the field names: `company_name, rc_number, legal_form, nif, nis, wilaya, address, activities, registration_date, company_status, source_url`. Separate activities with `;`. Dates can be `YYYY-MM-DD` or `DD/MM/YYYY`.

```bash
uv run python -m cnrc import-csv export.csv --source-url https://sidjilcom.cnrc.dz/
```

- Rows missing a name, RC number or source URL are logged and skipped.
- Rows are saved in batches (`--batch-size`, default 500). If a batch fails, its rows are retried one at a time.
- If the job stops partway, run the same command again to resume from the last completed batch. Use `--restart` to start over.

## Fetch from SIDJILCOM (your CNRC account)

```bash
uv run python -m cnrc scrape --date 2026-11-30        # or: docker compose run --rm cnrc scrape --date 2026-11-30
```

- Logs in with `CNRC_USER_NAME` / `CNRC_USER_PASSWORD`, searches active companies ("Personnes Morales") by registration day, and follows the result pages.
- Stops at `--limit` companies (default 25) and waits `--delay` seconds between requests (default 3).
- Saves only what the result list shows: RC number, name, wilaya, status and the page URL. NIF, NIS, address and activities are on detail pages that need a paid subscription, so they stay empty.
- Stops if the site shows a CAPTCHA, or says the search matched too many results (pick another day).

## Docker

Two services: `db` (Postgres 16, on host port 5433) and `cnrc` (the importer). The `cnrc` service reads `.env` but always connects to `db`.

```bash
mkdir -p data && cp export.csv data/
docker compose run --rm cnrc init-db
docker compose run --rm cnrc import-csv data/export.csv --source-url https://sidjilcom.cnrc.dz/
docker compose exec db psql -U postgres -d derham -c "select count(*) from companies"
```

## Layout

```
cnrc/
  models.py            fields, RC normalization, validation
  db.py                engine, schema, batch upsert
  pipeline.py          batching, failure isolation, checkpoint/resume
  sources/csv_export.py  CSV export reader
  __main__.py          CLI
```

A new source (for example, a permitted SIDJILCOM web adapter) only needs to yield `(position, company_dict)` pairs into `pipeline.run`.

## Tests

```bash
uv run pytest
```
