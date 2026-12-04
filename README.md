# cncr-sync-engine

Fetches Algerian company records from CNRC/SIDJILCOM, saves them to Derham's PostgreSQL, and writes them to `results/companies.csv`. Companies are matched on their RC number, so running it again updates existing rows instead of adding duplicates.

## Quick start (Docker)

```bash
cp .env.example .env                     # set CNRC_USER_NAME and CNRC_USER_PASSWORD
docker compose up -d --wait db           # start Postgres
docker compose run --rm cnrc init-db     # create the companies table
docker compose run --rm cnrc scrape --date 2026-11-30 --limit 100
```

Open `results/companies.csv` to see what was fetched.

## Results: `results/companies.csv`

After every `scrape` or `import-csv` run, every company in the database is written to `results/companies.csv`, one row per company, sorted by RC number. You can also write it yourself at any time with `docker compose run --rm cnrc export` (`--out other.csv` for another path).

The file is UTF-8 with a BOM, so Excel and LibreOffice show accents and Arabic correctly.

| Column | Meaning | Filled by the scraper? |
|---|---|---|
| `company_name` | Raison sociale / nom commercial | yes |
| `rc_number` | Registre du commerce number, e.g. `16B0116732` | yes |
| `wilaya` | Wilaya of registration | yes |
| `company_status` | e.g. `Actif/Conforme` | yes |
| `source` | Always `CNRC` | yes |
| `source_url` | The SIDJILCOM results page the company was read from | yes |
| `scraped_at` | When the row was last saved (UTC) | yes |
| `legal_form`, `nif`, `nis`, `address`, `activities`, `registration_date` | Only on SIDJILCOM's paid detail pages | no, empty (only a CSV import can fill them) |

The current file has 100 active companies registered on 2026-11-30, fetched in 10 result pages.

## Fetch from SIDJILCOM (your CNRC account)

```bash
docker compose run --rm cnrc scrape --date 2026-11-30 --limit 100
```

How it works:
1. Logs in with `CNRC_USER_NAME` / `CNRC_USER_PASSWORD` from `.env`.
2. Opens the company search ("Répertoire des commerçants" → "Personnes Morales") and searches active companies for one registration day (`--date`).
3. Reads the results 10 per page and follows the "Suivant" link to the next page.
4. Stops at `--limit` companies (default 25). It waits `--delay` seconds before every request (default 3), so 100 companies take about a minute.
5. Saves to Postgres, then writes `results/companies.csv`.

Limits:
- Only what the result list shows is saved. The "Détail" pages ask for a paid subscription, and the scraper doesn't try to get around that.
- It stops if the site shows a CAPTCHA, or says the search matched too many results. In that case, pick another day.
- `--limit` applies per run. Running another `--date` adds more companies.
- If a run stops partway, run the same command again to resume. Use `--restart` to start over.

## Import a CNRC CSV export

Column headers must match the field names: `company_name, rc_number, legal_form, nif, nis, wilaya, address, activities, registration_date, company_status, source_url`. Separate activities with `;`. Dates can be `YYYY-MM-DD` or `DD/MM/YYYY`.

```bash
mkdir -p data && cp export.csv data/
docker compose run --rm cnrc import-csv data/export.csv --source-url https://sidjilcom.cnrc.dz/
```

- Rows missing a name, RC number or source URL are logged and skipped.
- Reads at most `--limit` rows (default 25), saved in batches of `--batch-size` (default 500). If a batch fails, its rows are retried one at a time.

## Docker services

- `db`: Postgres 16 on host port 5433 (`docker compose exec db psql -U postgres -d derham`).
- `cnrc`: the scraper/importer. It reads `.env` but always connects to `db`, and runs as your user so the files it writes in `data/` and `results/` belong to you.

Without Docker: `uv sync`, set `DATABASE_URL` in `.env`, and replace `docker compose run --rm cnrc` with `uv run python -m cnrc`.

## Layout

```
cnrc/
  models.py              fields, RC number normalization, validation
  db.py                  engine, schema, batch upsert, CSV export
  pipeline.py            batching, failure isolation, checkpoint/resume
  sources/sidjilcom.py   SIDJILCOM login, search and result pages
  sources/csv_export.py  CSV export reader
  __main__.py            command line
results/companies.csv    latest export of all companies
```

## Tests

```bash
uv run pytest
```
