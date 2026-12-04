from datetime import date

from cnrc import pipeline
from cnrc.models import normalize_rc
from cnrc.sources import csv_export


def company(rc, name="ACME", url="https://sidjilcom.cnrc.dz/x"):
    return {"company_name": name, "rc_number": rc, "source_url": url}


def test_normalize_rc():
    assert normalize_rc(" 16/00 - 1234567 b 20 ") == "16/00-1234567B20"
    assert normalize_rc("   ") is None
    assert normalize_rc(None) is None


def test_parse_date():
    assert csv_export.parse_date("2020-03-01") == date(2020, 3, 1)
    assert csv_export.parse_date("01/03/2020") == date(2020, 3, 1)
    assert csv_export.parse_date("") is None


def test_run_validates_dedupes_and_isolates_failures(tmp_path):
    saved_batches = []

    def save(batch):
        if any(c["rc_number"] == "BAD" for c in batch):
            raise RuntimeError("db error")
        saved_batches.append(batch)

    records = [
        (1, company("A1")),
        (2, company("a 1", name="ACME v2")),  # duplicate RC, last wins
        (3, company(None)),                    # invalid
        (4, company("BAD")),                   # fails in db
        (5, company("B2")),
    ]
    cp = pipeline.Checkpoint(tmp_path / "cp")
    saved, failed = pipeline.run(records, save, cp, batch_size=10)

    assert (saved, failed) == (2, 2)
    names = [c["company_name"] for b in saved_batches for c in b]
    assert names == ["ACME v2", "ACME"]
    assert not cp.path.exists()


def test_run_resumes_from_checkpoint(tmp_path):
    cp = pipeline.Checkpoint(tmp_path / "cp")
    cp.save(2)
    seen = []
    pipeline.run([(i, company(f"R{i}")) for i in range(1, 5)], seen.extend, cp, batch_size=1)
    assert [c["rc_number"] for c in seen] == ["R3", "R4"]


def test_csv_read(tmp_path):
    f = tmp_path / "export.csv"
    f.write_text(
        "company_name,rc_number,registration_date,activities\n"
        "ACME,16/00-1,31/12/2019,Import; Export\n",
        encoding="utf-8",
    )
    [(n, c)] = list(csv_export.read(f, "https://sidjilcom.cnrc.dz/"))
    assert n == 1
    assert c["registration_date"] == date(2019, 12, 31)
    assert c["activities"] == ["Import", "Export"]
    assert c["source_url"] == "https://sidjilcom.cnrc.dz/"


def test_sidjilcom_parse_results():
    from bs4 import BeautifulSoup
    from cnrc.sources import sidjilcom

    html = """<table><tbody class="table-data">
      <tr><td> 16B0000001 </td><td> SARL TEST </td><td> CHERAGA/ALGER </td><td><span> Actif/Conforme </span></td><td>Détail</td></tr>
    </tbody></table>"""
    [c] = sidjilcom.parse_results(BeautifulSoup(html, "html.parser"), "https://sidjilcom.cnrc.dz/p1")
    assert c == {"rc_number": "16B0000001", "company_name": "SARL TEST", "wilaya": "ALGER",
                 "company_status": "Actif/Conforme", "source_url": "https://sidjilcom.cnrc.dz/p1"}


def test_write_csv(tmp_path):
    import csv
    from cnrc import db

    out = tmp_path / "r" / "companies.csv"
    n = db.write_csv([{"company_name": "B", "rc_number": "2"}, {"company_name": "A", "rc_number": "1", "activities": ["x", "y"]}], out)
    rows = list(csv.DictReader(out.open(encoding="utf-8-sig")))
    assert n == 2
    assert [r["rc_number"] for r in rows] == ["1", "2"]
    assert rows[0]["activities"] == "x; y" and rows[0]["source"] == "CNRC"
