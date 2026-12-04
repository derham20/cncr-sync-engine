# cncr-sync-engine: proof of concept

This proves that Algerian company records can be fetched automatically from **CNRC / SIDJILCOM** (https://sidjilcom.cnrc.dz) with a CNRC account, and saved as a clean CSV, ready to load into Derham's PostgreSQL.

**Result:** [`results/companies.csv`](results/companies.csv) holds **100 real companies**: active "Personnes Morales" registered on 2026-11-30, fetched in about one minute.

## Run it

You need Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                                   # creates .venv and installs dependencies
cp .env.example .env                      # then set CNRC_USER_NAME and CNRC_USER_PASSWORD
uv run python -m cnrc scrape --date 2026-11-30 --limit 100
```

Expected output:

```
INFO Logged in to SIDJILCOM
INFO Processed up to record 100 (saved 100, failed 0)
INFO Done: 100 saved, 0 failed
INFO Wrote 100 companies to results/companies.csv
```

Then open `results/companies.csv` in Excel, LibreOffice or any editor.

## How it works

1. **Login:** signs in to SIDJILCOM with the account in `.env`, the same way the login form does. The site shows no CAPTCHA.
2. **Search:** opens "Répertoire des commerçants" → "Personnes Morales" and searches active companies for one registration day (`--date`).
3. **Pages:** reads the result table, 10 companies per page, and follows the "Suivant" (next) link.
4. **Stop:** stops at `--limit` companies (default 25), so it never requests more pages than needed.
5. **Clean:** skips rows with no name or RC number, and merges duplicate RC numbers (`16b 000 1` and `16B0001` are the same company).
6. **Save:** writes `results/companies.csv`, sorted by RC number.

It's polite to the site: it waits `--delay` seconds before every request (default 3). 100 companies take about 12 requests, roughly one minute.

## What's in the CSV

| Column | Example | Filled? |
|---|---|---|
| `company_name` | `SARL TRAMZ OUEST` | yes |
| `rc_number` | `16B0116732` | yes |
| `wilaya` | `ORAN` | yes |
| `company_status` | `Actif/Conforme` | yes |
| `source` | `CNRC` | yes |
| `source_url` | the SIDJILCOM results page the company was read from | yes |
| `scraped_at` | `2026-12-04T23:25:02+00:00` (UTC) | yes |
| `legal_form`, `nif`, `nis`, `address`, `activities`, `registration_date` | | no, empty |

The empty columns exist only on SIDJILCOM's "Détail" pages, which need a paid subscription. The scraper doesn't try to get around that and never makes up a value. Subscribing would be the way to fill them.

## Limits of this proof of concept

- **Data:** one search day per run. For more companies, run other `--date` values.
- **Too many results:** the site refuses searches with too many results ("Résultat Trop Grand"). The scraper stops and asks for a narrower search; one day works.
- **Fragile:** it depends on SIDJILCOM's current page layout. A site redesign would need a parser update in `cnrc/sources/sidjilcom.py`.
- **CAPTCHA:** if the site starts showing one, the scraper stops instead of trying to solve it.

## Next step: save into Derham's PostgreSQL

The database part is already written. Set `DATABASE_URL` in `.env`, then:

```bash
uv run python -m cnrc init-db             # creates the `companies` table if missing
uv run python -m cnrc scrape --date 2026-11-30 --limit 100
```

With a database, companies are inserted or updated by RC number (no duplicates), saved in batches, and an interrupted run resumes where it stopped. `results/companies.csv` is then exported from the database.

Other commands:
- `export`: write the database to a CSV.
- `import-csv FILE`: load a CNRC CSV export.

## Code layout

```
cnrc/
  sources/sidjilcom.py   login, search, result pages, parsing
  sources/csv_export.py  reads a CNRC CSV export
  pipeline.py            validation, batches, resume
  models.py              fields, RC number normalization
  db.py                  PostgreSQL upsert and CSV writing
  __main__.py            command line
results/companies.csv    output of the proof of concept
tests/                   uv run pytest
```
