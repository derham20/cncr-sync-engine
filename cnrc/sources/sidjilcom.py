"""SIDJILCOM merchant directory (Personnes Morales), logged in with the user's CNRC account.

Only the result list is read (RC number, name, commune/wilaya, status). Detail pages
(NIF, NIS, address, activities) need a paid subscription and are not touched.
"""
import logging
import time
from collections.abc import Iterator

import requests
from bs4 import BeautifulSoup

from cnrc.config import require

log = logging.getLogger(__name__)

BASE = "https://sidjilcom.cnrc.dz"
LOGIN = "_com_liferay_login_web_portlet_LoginPortlet_"
PORTLET = "dz_cnrc_sidjilcom_recherchedetaillee_portlet_RechercheDetailleePortlet_INSTANCE_yxIgukiX3JGK"
NS = f"_{PORTLET}_"
SEARCH_PAGE = f"{BASE}/fr/group/sidjilcom/repertoire-des-commercants"


class Blocked(RuntimeError):
    """The site asked for something we must not get around (CAPTCHA, error, too many results)."""


class Client:
    def __init__(self, delay: float = 3.0):
        self.delay = delay
        self.http = requests.Session()
        self.http.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) derham-cnrc/0.1"

    def _request(self, method: str, url: str, **kw) -> requests.Response:
        time.sleep(self.delay)  # rate limit: one request every `delay` seconds
        r = self.http.request(method, url, timeout=60, **kw)
        r.raise_for_status()
        if "captcha" in r.text.lower():
            raise Blocked(f"CAPTCHA shown at {r.url}; stopping")
        return r

    def login(self) -> None:
        page = BeautifulSoup(self._request("GET", f"{BASE}/web/sidjilcom/login").text, "html.parser")
        form = page.find("input", {"name": LOGIN + "login"}).find_parent("form")
        data = {i["name"]: i.get("value", "") for i in form.find_all("input") if i.get("name")}
        data[LOGIN + "login"] = require("CNRC_USER_NAME")
        data[LOGIN + "password"] = require("CNRC_USER_PASSWORD")
        r = self._request("POST", form["action"], data=data)
        if "/group/" not in r.url:
            raise Blocked("CNRC login failed; check CNRC_USER_NAME / CNRC_USER_PASSWORD")
        log.info("Logged in to SIDJILCOM")

    def search(self, day: str) -> Iterator[tuple[int, dict]]:
        """Yield (position, company) for companies matching registration period `day` (YYYY-MM-DD)."""
        params = {"p_p_id": PORTLET, "p_p_lifecycle": 0, NS + "mvcPath": "/recherchePM.jsp"}
        form = BeautifulSoup(self._request("GET", SEARCH_PAGE, params=params).text, "html.parser").find("form", id=NS + "fm")
        data = {
            i["name"]: (i.get("value", "") if i.name == "input" else "-1")
            for i in form.find_all(["input", "select"])
            if i.get("name") and i.get("type") not in ("radio", "checkbox")
        }
        data |= {NS + "deb_immat": day, NS + "fin_immat": day, NS + "etat_commercant": "1"}
        r = self._request("POST", form["action"], data=data)

        pos = 0
        while True:
            page = BeautifulSoup(r.text, "html.parser")
            if "Trop Grand" in page.get_text():
                raise Blocked(f"Too many results for {day}; pick a narrower day")
            links = {a.get_text(strip=True): a["href"] for a in page.find_all("a", href=True) if NS + "cur=" in a["href"]}
            # The first page comes from a one-time form POST; cite its re-openable page-1 link instead.
            url = links.get("1", SEARCH_PAGE) if "p_p_lifecycle=1" in r.url else r.url
            for company in parse_results(page, url):
                pos += 1
                yield pos, company
            nxt = links.get("Suivant")
            if not nxt or nxt == r.url:
                return
            r = self._request("GET", nxt)


def parse_results(page: BeautifulSoup, source_url: str) -> list[dict]:
    rows = []
    for tr in page.select("table tbody.table-data tr:not(.lfr-template)"):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if len(cells) < 4:
            continue
        rc, name, place, status = cells[:4]
        rows.append({
            "rc_number": rc,
            "company_name": name,
            "wilaya": place.rsplit("/", 1)[-1].strip() or None,  # "COMMUNE/WILAYA"
            "company_status": status,
            "source_url": source_url,
        })
    return rows
