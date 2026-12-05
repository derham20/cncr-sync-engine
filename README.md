# cncr-sync-engine: proof of concept

**In short:** a Python script logs in to the official Algerian trade register (CNRC / SIDJILCOM) with a CNRC account, collects company records, and saves them to a CSV file. A test run collected **100 real companies** in about one minute:

![Result of the proof of concept: companies.csv with 101 lines (header + 100 companies); company rows hidden](docs/proof.png)

*The result file from a real run: 101 lines (header + 100 companies). Company rows are hidden here.*

---

## 1. What we do

We collect basic information about Algerian companies from **SIDJILCOM** (https://sidjilcom.cnrc.dz), the online service of the **CNRC** (Centre National du Registre du Commerce).

For each company we get:

| Field | Example |
|---|---|
| Company name (raison sociale) | `SARL TRAMZ OUEST` |
| RC number (registre du commerce) | `16B0116732` |
| Wilaya | `ORAN` |
| Status | `Actif/Conforme` |
| Source page | the SIDJILCOM page the company was read from |
| Date collected | `2026-12-04T23:25:02+00:00` |

The result is one CSV file, `results/companies.csv`, with one company per row. It opens in Excel or LibreOffice. The file is created on your machine when you run the script and is not committed to git (`results/` is gitignored); the screenshot above shows the file from a real run.

## 2. Why

- **Derham needs company data.** It needs a reliable list of Algerian companies in its own PostgreSQL database.
- **CNRC is the trusted source.** It's the official register, so names and RC numbers come from the authority itself, not from a third-party list.
- **Doing it by hand doesn't scale.** Searching SIDJILCOM page by page and copying results is slow and error-prone. A script does 100 companies in a minute, the same way every time.
- **Why a proof of concept first.** Before building the full system, we wanted to confirm four things:
  1. We can log in automatically with a CNRC account.
  2. The site allows it: `robots.txt` doesn't block automated access, and there's no CAPTCHA.
  3. The search results can be read reliably.
  4. The data comes out clean: no duplicates, no missing names, and every row traceable to its source page.

  All four are confirmed.

## 3. How

### 3.1 Run it

You need Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                                   # creates .venv and installs dependencies
cp .env.example .env                      # then set CNRC_USER_NAME and CNRC_USER_PASSWORD
uv run python -m cnrc scrape --date 2026-11-30 --limit 100
```

Output:

```
INFO Logged in to SIDJILCOM
INFO Processed up to record 100 (saved 100, failed 0)
INFO Done: 100 saved, 0 failed
INFO Wrote 100 companies to results/companies.csv
```

| Option | Meaning | Default |
|---|---|---|
| `--date` | Registration day to search (`YYYY-MM-DD`) | required |
| `--limit` | Maximum number of companies | 25 |
| `--delay` | Seconds to wait before each request | 3 |

### 3.2 What the script does, step by step

```mermaid
flowchart LR
    ENV[".env<br/>CNRC account"] --> L["1. Login"]
    L --> S["2. Search<br/>one registration day"]
    S --> P["3. Read result page<br/>10 companies"]
    P --> C["4. Clean<br/>skip invalid, merge duplicates"]
    C --> Q{"limit reached<br/>or last page?"}
    Q -- no --> N["follow 'Suivant'<br/>wait --delay"] --> P
    Q -- yes --> O[("5. results/companies.csv")]
```

What happens between the script and the site:

```mermaid
sequenceDiagram
    autonumber
    participant U as You
    participant S as cnrc script
    participant W as sidjilcom.cnrc.dz
    U->>S: scrape --date 2026-11-30 --limit 100
    S->>W: GET login page
    S->>W: POST username + password (from .env)
    W-->>S: session cookie (logged in)
    S->>W: GET company search form
    S->>W: POST search (day, active companies)
    W-->>S: results page 1 (10 companies)
    loop until --limit or last page
        Note over S: wait --delay seconds
        S->>W: GET next page ("Suivant")
        W-->>S: 10 more companies
    end
    S->>S: clean + deduplicate by RC number
    S-->>U: results/companies.csv
```

1. **Login:** opens the SIDJILCOM login page and submits the username and password from `.env`, exactly like the browser form.
2. **Search:** opens *Répertoire des commerçants → Personnes Morales* (companies) and searches for active companies registered on `--date`.
3. **Read pages:** the site shows 10 results per page. The script reads each table row (RC number, name, commune/wilaya, status), then follows the *Suivant* (next) link. It stops as soon as it reaches `--limit`, so it never requests extra pages.
4. **Clean:**
   - Skips rows without a name or RC number.
   - Treats RC numbers that differ only in spacing or case as the same (`16b 000 1` = `16B0001`) and keeps one row.
   - Keeps only the wilaya from "COMMUNE/WILAYA".
5. **Save:** writes `results/companies.csv`, sorted by RC number. The file is UTF-8 with a BOM, so Excel shows accents correctly.

### 3.3 Design choices and why

| Choice | Why |
|---|---|
| Plain HTTP requests (`requests` + `BeautifulSoup`), no browser | The site works without JavaScript for these pages. This is faster, lighter and simpler than a headless browser. |
| A pause of `--delay` seconds before every request | Stays polite to the site: about 12 requests for 100 companies. |
| `--limit` cap | Collect only what we need and keep each run small. |
| Stop on CAPTCHA or "too many results" | We respect the site's protections instead of working around them. |
| No paid detail pages | NIF, NIS, address and activities are on "Détail" pages that need a paid subscription. We don't get around that, and we never make up values, so those columns stay empty. |
| `source_url` on every row | Each record can be checked against the official page it came from. |
| Credentials in `.env`, which is gitignored | Passwords never go into code or git. |
| uv | One command (`uv sync`) gives everyone the same Python environment, from `uv.lock`. |

## 4. Limits

- **One day per run:** each run searches a single registration day. For more companies, run it again with other `--date` values.
- **Too many results:** SIDJILCOM refuses searches that match too many companies ("Résultat Trop Grand"). The script stops and asks for a narrower search; a single day works.
- **Fewer fields:** only the fields in the result list are available without a paid subscription.
- **Fragile:** the script depends on the site's current page layout. A redesign means updating `cnrc/sources/sidjilcom.py`.

## 5. Next step: save into Derham's PostgreSQL

The database code is already written. Set `DATABASE_URL` in `.env`, then:

```bash
uv run python -m cnrc init-db             # creates the `companies` table if missing
uv run python -m cnrc scrape --date 2026-11-30 --limit 100
```

```mermaid
flowchart LR
    W["SIDJILCOM"] --> S["cnrc scrape"]
    S --> D{"DATABASE_URL<br/>set?"}
    D -- "no: proof of concept" --> CSV[("results/companies.csv")]
    D -- yes --> PG[("Derham PostgreSQL<br/>companies table")]
    PG -- export --> CSV
```

With a database:
- Each company is inserted, or updated if its RC number already exists, so there are no duplicates.
- Rows are saved in batches. If one row fails, the others are still saved and the failure is logged.
- An interrupted run continues where it stopped.
- `results/companies.csv` is then exported from the database.

Other commands: `export` (database to CSV) and `import-csv FILE` (load a CSV file).

## 6. Code layout

```mermaid
flowchart TB
    CLI["__main__.py<br/>command line"] --> SRC
    subgraph SRC["sources/ (where data comes from)"]
        WEB["sidjilcom.py<br/>website"]
        FILE["csv_export.py<br/>CSV file"]
    end
    SRC -- "(position, company)" --> PIPE["pipeline.py<br/>validate, batch, resume"]
    PIPE --> MOD["models.py<br/>RC normalization"]
    PIPE --> DB["db.py"]
    DB --> PG[("PostgreSQL")]
    DB --> CSV[("results/companies.csv")]
```

```
cnrc/
  sources/sidjilcom.py   login, search, result pages, parsing
  sources/csv_export.py  reads a CNRC CSV export
  pipeline.py            validation, batches, resume
  models.py              fields, RC number normalization
  db.py                  PostgreSQL upsert and CSV writing
  __main__.py            command line
docs/proof.png           screenshot of the proof-of-concept result
results/companies.csv    created when you run it (gitignored)
tests/                   run with: uv run pytest
```
