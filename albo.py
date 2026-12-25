"""Albo Pretorio (official notice board) readers.

Two source modes use this module:

* ``halley_albo``: Halley EG portals, read through their session-based commands.
* ``albo_html``: server-rendered lists on Halley "mc", Maggioli JCityGov, OpenWeb,
  dgegovpa.it, APKAPPA Hypersic, TINN and PA Digitale Urbi. The layout is recognised from the page itself.

Every notice is kept, so a feed matches the official list. The subject of notices
about private individuals (marriage banns, service of documents, ...) is redacted:
the albo publishes them for a limited time, and feeds are copied on.
"""

from __future__ import annotations

from collections.abc import Callable
import re
import threading
import time
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
import requests
import rfeed

from plone_rss import (
    CONNECT_TIMEOUT_SECONDS,
    HEADER_USER_AGENT,
    HTML_PARSER,
    MAX_FETCH_ATTEMPTS,
    NonRetryableHttpError,
    REQUEST_TIMEOUT_SECONDS,
    RETRY_BACKOFF_SECONDS,
    USER_AGENT,
    check_server_available,
    geo_proxies_for_url,
    is_retryable_status,
    parse_italian_date,
    record_server_result,
    sanitize_xml_text,
    server_address,
    sort_items_newest_first,
)

# Thousands of albi sit on a few vendor servers, so cap parallel sessions per IP.
MAX_SESSIONS_PER_SERVER = 6
MAX_LIST_PAGES = 10

PERSONAL_TYPE_PATTERN = re.compile(
    r"matrimon|cittadinanza|notific|casa (?:comunale|del comune)|deposito (?:di |degli )?att[io]\b|irreperibil|busta chiusa"
    r"|cambi\w*\s+(?:di\s+|del\s+)?(?:nome|cognome)|liste? di leva|leva militare|contravvenzion"
    r"|cancellazion\w* anagrafic",
    re.I,
)
PERSONAL_SUBJECT_PATTERN = re.compile(
    r"pubblicazion\w* (?:di )?matrimoni|irreperibil|busta chiusa|deposito (?:di |degli )?att[io]\b"
    r"|art\w*\.?\s*14[03]\s+(?:del\s+)?c\.?\s*p\.?\s*c"
    r"|cambi\w*\s+(?:di\s+|del\s+)?(?:nome|cognome)|cancellazion\w* anagrafic"
    r"|\btso\b|trattament\w* sanitari\w* obbligatori|\bsigg?\.|\bsig(?:ra|na|ri)\b|\bsignor[aei]?\b|\bnat[oa] (?:a|il)\b"
    r"|\b[A-Z]{6}\d{2}[A-EHLMPRST]\d{2}[A-Z]\d{3}[A-Z]\b",
    re.I,
)

REDACTED_SUBJECT = "Oggetto disponibile sull'albo ufficiale"
MISSING_SUBJECT = "Oggetto non indicato"
# The only details kept on a redacted notice; others (sender, office, ...) may hold names.
SAFE_DETAIL_PATTERN = re.compile(
    r"^(?:Pubblicazione (?:n\. )?[\d/ .-]+|Registro n\. [\d/ .-]+"
    r"|Pubblicazione dal [\d/-]+(?: al [\d/-]+)?)$",
    re.I,
)

_server_slots: dict[str, threading.BoundedSemaphore] = {}
_server_slots_lock = threading.Lock()


def server_slot(url: str) -> threading.BoundedSemaphore:
    """Return the semaphore shared by every albo on the same server."""
    address = server_address(url)
    with _server_slots_lock:
        return _server_slots.setdefault(
            address, threading.BoundedSemaphore(MAX_SESSIONS_PER_SERVER)
        )


def squash(node: object) -> str:
    """Return a node's text (or a string) with whitespace collapsed."""
    text = node if isinstance(node, str) else node.get_text(" ", strip=True) if node else ""
    return sanitize_xml_text(" ".join(text.split()))


def decode_body(response: requests.Response) -> str:
    """Decode a page whose declared charset is often wrong (UTF-8, else CP1252)."""
    try:
        return response.content.decode("utf-8")
    except UnicodeDecodeError:
        return response.content.decode("cp1252", errors="replace")


def is_personal_notice(kind: str, subject: str) -> bool:
    """Return True for notices that typically name private individuals."""
    return bool(
        PERSONAL_TYPE_PATTERN.search(kind) or PERSONAL_SUBJECT_PATTERN.search(f"{kind} {subject}")
    )


def build_item(
    kind: str,
    subject: str,
    link: str,
    start: str,
    details: list[str],
) -> rfeed.Item | None:
    """Build one RSS item, or None if it has no date. Sensitive subjects are redacted."""
    pub_date = parse_italian_date(start)
    if pub_date is None:
        return None
    if is_personal_notice(kind, subject):
        subject = REDACTED_SUBJECT
        details = [detail for detail in details if SAFE_DETAIL_PATTERN.match(detail)]
    subject = subject or MISSING_SUBJECT
    return rfeed.Item(
        title=f"{kind}: {subject}" if kind else subject,
        link=link,
        description=" · ".join(filter(None, details)),
        guid=rfeed.Guid(link, isPermaLink=False),
        pubDate=pub_date,
    )


def period_text(start: str, end: str) -> str:
    """Describe the publication period."""
    return f"Pubblicazione dal {start} al {end}" if end else f"Pubblicazione dal {start}"


# --- Halley EG (halley_albo) -------------------------------------------------

# The page posts "&F=<function>" commands to a per-session program whose path is
# published in <meta name="jb">.
EG_SESSION_PATTERN = re.compile(r'<meta\s+name="jb"\s+content="(/[^"]+)"', re.I)
EG_LIST_COMMAND = "&F=MC01"
EG_PAGE_COMMAND = "&F=PMC02&1={page}"
EG_NUMBER_PATTERN = re.compile(r"Pubblicazione n\.\s*(\d+)", re.I)
EG_PERIOD_PATTERN = re.compile(r"Pubblicazione dal\s*(\d{1,2}-\d{1,2}-\d{4})", re.I)
EG_TYPE_PATTERN = re.compile(r"^Tipo:\s*(.+)$", re.I)
EG_SKIPPED_DETAIL_PATTERN = re.compile(
    r"^Pubblicazione n\.|^Registro generale n\.\s*0?\s*del$|^Atto n\.\s*del$|:$", re.I
)
EG_BLANK_TAIL_PATTERN = re.compile(r"\s+(?:al|del)$", re.I)


def parse_halley_eg(soup: BeautifulSoup, page_url: str) -> list[rfeed.Item]:
    """Parse a Halley EG list.

    Publications have no permalink (details live in the server session), so items
    link to the albo page with a stable "#pubblicazione-<year>-<number>" fragment.
    """
    items: list[rfeed.Item] = []
    for card in soup.select("div.cmp-card"):
        title_node = card.select_one("a[onclick*=MC02] .card-title")
        text = squash(card)
        number = EG_NUMBER_PATTERN.search(text)
        period = EG_PERIOD_PATTERN.search(text)
        if title_node is None or number is None or period is None:
            continue

        spans = [squash(span) for span in card.select("div.row span")]
        details = [
            EG_BLANK_TAIL_PATTERN.sub("", span).replace("n. del", "del")
            for span in spans
            if not EG_SKIPPED_DETAIL_PATTERN.search(span)
        ]
        kind = next((m.group(1) for span in spans if (m := EG_TYPE_PATTERN.match(span))), "")
        year = period.group(1)[-4:]
        item = build_item(
            kind,
            squash(title_node),
            f"{page_url}#pubblicazione-{year}-{number.group(1)}",
            period.group(1),
            [f"Pubblicazione n. {number.group(1)}", *details],
        )
        if item is not None:
            items.append(item)
    return items


# --- Server-rendered lists (albo_html) ---------------------------------------


def parse_halley_mc(soup: BeautifulSoup, page_url: str) -> list[rfeed.Item]:
    """Parse Halley "Messi comunali" lists (/mc/mc_p_ricerca.php)."""
    items: list[rfeed.Item] = []
    for row in soup.select("tr:has(a[href*='mc_p_dettaglio.php'])"):
        fields: dict[str, str] = {}
        # Each row is rendered twice (desktop and mobile): keep the first value.
        for label in row.select("strong"):
            value = label.find_next_sibling("div")
            if value is not None:
                fields.setdefault(squash(label), squash(value))
        anchor = row.select_one("a[href*='mc_p_dettaglio.php']")
        start = fields.get("Data inizio", "")
        act = fields.get("Numero atto", "")
        item = build_item(
            fields.get("Tipo", ""),
            squash(anchor) or fields.get("Oggetto", ""),
            urljoin(page_url, anchor["href"]),
            start,
            [
                f"Pubblicazione n. {fields.get('Numero pubblicazione', '')}",
                f"Mittente: {fields['Mittente']}" if fields.get("Mittente") else "",
                f"Atto n. {act} del {fields.get('Data atto', '')}" if act else "",
                period_text(start, fields.get("Data fine", "")),
            ],
        )
        if item is not None:
            items.append(item)
    return items


def parse_jcitygov(soup: BeautifulSoup, page_url: str) -> list[rfeed.Item]:
    """Parse Maggioli JCityGov lists (/web/trasparenza/papca-ap)."""
    items: list[rfeed.Item] = []
    for row in soup.select("tr.master-detail-list-line"):
        anchor = row.select_one("a[href*='/papca/display/']")
        period = squash(row.select_one("td.periodo-pubblicazione")).split()
        if anchor is None or not period:
            continue
        kind_node = row.select_one(".categoria_sottocategoria") or row.select_one("td.categoria")
        category = squash(row.select_one("td.categoria"))
        link = urljoin(page_url, anchor["href"]).split("?")[0]
        item = build_item(
            squash(kind_node) or category,
            squash(row.select_one("td.oggetto")),
            link,
            period[0],
            [
                f"Pubblicazione n. {squash(row.select_one('td.annonumeroregistrazione'))}",
                f"Tipo: {category}" if category else "",
                period_text(period[0], period[1] if len(period) > 1 else ""),
            ],
        )
        if item is not None:
            items.append(item)
    return items


def parse_openweb(soup: BeautifulSoup, page_url: str) -> list[rfeed.Item]:
    """Parse OpenWeb lists (/openweb/albo/albo_pretorio.php)."""
    items: list[rfeed.Item] = []
    for row in soup.select("tr:has(a[href*='albo_dettagli.php'])"):
        cells = [squash(cell) for cell in row.select("td")]
        if len(cells) < 5:
            continue
        number, subject, act, start, end = cells[:5]
        item = build_item(
            re.split(r"\s+(?:nr?|num)\.", act, maxsplit=1, flags=re.I)[0],
            subject,
            urljoin(page_url, row.select_one("a[href*='albo_dettagli.php']")["href"]),
            start,
            [f"Pubblicazione n. {number}", act, period_text(start, end)],
        )
        if item is not None:
            # "?id=" is unrelated to the publication, so identify by its number.
            item.guid = rfeed.Guid(f"{page_url}#{number}", isPermaLink=False)
            items.append(item)
    return items


def parse_dgegovpa(soup: BeautifulSoup, page_url: str) -> list[rfeed.Item]:
    """Parse dgegovpa.it lists (/<Comune>/Albo/Albo)."""
    items: list[rfeed.Item] = []
    for date_node in soup.select("[id*='RptAlbo_ctl'][id$='_divThird']"):
        row = date_node.find_parent("div", class_="col-lg-2").parent
        anchor = row.select_one("[id^=det]")
        number = squash(row.select_one("[id$='_divFirst']"))
        start = squash(date_node)
        if anchor is None:
            continue
        kind = next(
            (
                squash(entry.select_one("strong"))
                for entry in row.select("li")
                if squash(entry).startswith("Tipo documento")
            ),
            "",
        )
        item = build_item(
            kind,
            squash(row.select_one(".col-lg-10 > .h5")),
            f"{page_url}#{anchor['id']}",
            start,
            [
                f"Pubblicazione {number}",
                f"Tipo: {kind}" if kind else "",
                period_text(start, squash(row.select_one("[id$='_txtAffissione']"))),
            ],
        )
        if item is not None:
            items.append(item)
    return items


def parse_hypersic(soup: BeautifulSoup, page_url: str) -> list[rfeed.Item]:
    """Parse APKAPPA Hypersic lists (/portale/albopretorio/albopretorioconsultazione.aspx)."""
    items: list[rfeed.Item] = []
    for row in soup.select("tr:has(input[id*='table_hidden_row_'])"):
        cells = [squash(cell) for cell in row.find_all("td", recursive=False)]
        if len(cells) < 8:
            continue
        # Leading columns vary between installations; the last six do not.
        register, subject, kind, office, start, end = cells[-6:]
        record_id = row.select_one("input[id*='table_hidden_row_']")["id"].rsplit("_", 1)[1]
        item = build_item(
            kind,
            subject,
            f"{page_url}#pubblicazione-{record_id}",
            start,
            [
                f"Registro n. {register}" if register else "",
                f"Ufficio: {office}" if office else "",
                period_text(start, end),
            ],
        )
        if item is not None:
            items.append(item)
    return items


def parse_tinnvision(soup: BeautifulSoup, page_url: str) -> list[rfeed.Item]:
    """Parse TINN lists (albo.tinnvision.cloud/?ente=<code>)."""
    items: list[rfeed.Item] = []
    for row in soup.select("tr:has(a[data-target='#modalDettaglio'][data-id])"):
        cells = [squash(cell) for cell in row.find_all("td", recursive=False)]
        anchor = row.select_one("a[data-target='#modalDettaglio'][data-id]")
        if len(cells) < 5:
            continue
        start, _, end = cells[-1].partition(" - ")
        item = build_item(
            cells[3].strip(" -"),
            squash(anchor),
            f"{page_url}#pubblicazione-{anchor['data-id']}",
            start,
            [
                f"Pubblicazione n. {cells[1]}",
                f"Provenienza: {cells[2]}" if cells[2] else "",
                period_text(start, end),
            ],
        )
        if item is not None:
            items.append(item)
    return items


# Urbi serves an empty search form; its script then posts it to get the list.
URBI_PATH_PATTERN = re.compile(r"/urbi/progs/urp/ur1ME00[12]\.sto$", re.I)
URBI_LIST_EVENT = "&StwEvent=910001"
URBI_LIST_FORM = {"Stepper_Id": "idStepper1", "Stepper_StepAttivo": "2", "OggettoType": "%like%"}
URBI_PAGE_FIELD = "ElencoPubblicazioni_PaginaCorrente"
URBI_PERIOD_PATTERN = re.compile(
    r"in pubblicazione dal (\d{2}-\d{2}-\d{4})(?: al (\d{2}-\d{2}-\d{4}))?.*?"
    r"(?:\(reg\. ([^)]+)\))?$",
    re.I,
)
URBI_ID_PATTERN = re.compile(r"IdMePubblica=(\d+)")


def parse_urbi(soup: BeautifulSoup, page_url: str) -> list[rfeed.Item]:
    """Parse Urbi lists. Expired notices, which Urbi lists too, are left out."""
    items: list[rfeed.Item] = []
    for button in soup.select("button[data-w3cbt-button-modale-url*='IdMePubblica=']"):
        row = button.find_parent("tr")
        cells = row.find_all("td", recursive=False) if row else []
        if len(cells) < 2 or "archivio" in squash(cells[0]).lower():
            continue
        period = URBI_PERIOD_PATTERN.search(squash(cells[1]))
        values = [squash(node) for node in cells[1].select("strong")]
        if period is None or len(values) < 3:
            continue
        sender, category, subject = values[:3]
        start, end, register = period.groups()
        record_id = URBI_ID_PATTERN.search(button["data-w3cbt-button-modale-url"]).group(1)
        item = build_item(
            category.rsplit("/", 1)[-1],
            subject,
            f"{page_url}#pubblicazione-{record_id}",
            start,
            [
                f"Pubblicazione n. {register}" if register else "",
                f"Mittente: {sender}" if sender else "",
                period_text(start, end or ""),
            ],
        )
        if item is not None:
            items.append(item)
    return items


# Text that only appears in one layout's list, so the page is parsed just once.
HTML_LAYOUTS: tuple[tuple[str, Callable[[BeautifulSoup, str], list[rfeed.Item]]], ...] = (
    ("mc_p_dettaglio.php?", parse_halley_mc),
    ("/papca/display/", parse_jcitygov),
    ("albo_dettagli.php?", parse_openweb),
    ("RptAlbo_ctl", parse_dgegovpa),
    ("table_hidden_row_", parse_hypersic),
    ("#modalDettaglio", parse_tinnvision),
)
JCITYGOV_NEXT_PATTERN = re.compile(r"paginationAction=NEXT")


def next_page_url(soup: BeautifulSoup, page_url: str) -> str | None:
    """Return the "next page" link of a list, where the layout has plain links."""
    anchor = soup.select_one("a[title='Pagina successiva'][href*='pag=']") or soup.find(
        "a", href=JCITYGOV_NEXT_PATTERN
    )
    return urljoin(page_url, anchor["href"]) if anchor is not None else None


# --- Fetching ----------------------------------------------------------------


def collect_pages(
    first_page: BeautifulSoup,
    parse: Callable[[BeautifulSoup], list[rfeed.Item]],
    fetch_next: Callable[[BeautifulSoup, int], BeautifulSoup | None],
    max_items: int,
) -> list[rfeed.Item]:
    """Read list pages until max_items notices are read or the list ends."""
    kept: dict[str, rfeed.Item] = {}
    soup: BeautifulSoup | None = first_page
    for page in range(1, MAX_LIST_PAGES + 1):
        new_items = [item for item in parse(soup) if item.guid.guid not in kept]
        if not new_items:
            break
        kept.update((item.guid.guid, item) for item in new_items)
        if len(kept) >= max_items:
            break
        soup = fetch_next(soup, page + 1)
        if soup is None:
            break
    return sort_items_newest_first(list(kept.values()))[:max_items]


def read_albo(page_url: str, max_items: int, session: requests.Session, eg: bool) -> list[rfeed.Item]:
    """Read one albo in a single HTTP session."""
    timeout = (CONNECT_TIMEOUT_SECONDS, REQUEST_TIMEOUT_SECONDS)

    def load(response: requests.Response) -> BeautifulSoup:
        response.raise_for_status()
        return BeautifulSoup(decode_body(response), HTML_PARSER)

    if URBI_PATH_PATTERN.search(urlparse(page_url).path):

        def fetch_urbi(page: int) -> BeautifulSoup:
            soup = load(
                session.post(
                    f"{page_url}{URBI_LIST_EVENT}",
                    data={**URBI_LIST_FORM, URBI_PAGE_FIELD: str(page)},
                    timeout=timeout,
                )
            )
            if soup.select_one("[data-w3cbt-widget='table']") is None:
                raise NonRetryableHttpError(f"No Urbi albo list found at {page_url}")
            return soup

        return collect_pages(
            fetch_urbi(1),
            lambda soup: parse_urbi(soup, page_url),
            lambda _soup, page: fetch_urbi(page),
            max_items,
        )

    response = session.get(page_url, timeout=timeout)
    response.raise_for_status()

    if eg:
        match = EG_SESSION_PATTERN.search(decode_body(response))
        if match is None:
            raise NonRetryableHttpError(f"No Halley albo session found at {page_url}")
        command_url = urljoin(response.url, match.group(1))

        def run(command: str) -> BeautifulSoup:
            return load(
                session.post(
                    command_url,
                    data=command.encode(),
                    headers={"Content-Type": "text/plain;charset=UTF-8"},
                    timeout=timeout,
                )
            )

        first_page = run(EG_LIST_COMMAND)
        total_text = squash(first_page.select_one("#totalePagine"))
        total_pages = int(total_text) if total_text.isdigit() else 1
        return collect_pages(
            first_page,
            lambda soup: parse_halley_eg(soup, page_url),
            lambda _soup, page: (
                run(EG_PAGE_COMMAND.format(page=page)) if page <= total_pages else None
            ),
            max_items,
        )

    html_text = decode_body(response)
    parser = next((parse for marker, parse in HTML_LAYOUTS if marker in html_text), None)
    if parser is None:
        raise NonRetryableHttpError(f"No supported albo list found at {page_url}")

    def fetch_next(soup: BeautifulSoup, _page: int) -> BeautifulSoup | None:
        url = next_page_url(soup, response.url)
        return load(session.get(url, timeout=timeout)) if url else None

    return collect_pages(
        BeautifulSoup(html_text, HTML_PARSER),
        lambda soup: parser(soup, response.url),
        fetch_next,
        max_items,
    )


def fetch_albo_items(
    page_url: str,
    max_items: int,
    eg: bool,
    attempts: int = MAX_FETCH_ATTEMPTS,
) -> list[rfeed.Item]:
    """Fetch an albo, restarting the whole session on transient errors."""
    proxies = geo_proxies_for_url(page_url)
    for attempt in range(1, attempts + 1):
        try:
            with server_slot(page_url), requests.Session() as session:
                # Checked after waiting for a slot: the server may have failed meanwhile.
                if proxies is None:
                    check_server_available(page_url)
                session.headers[HEADER_USER_AGENT] = USER_AGENT
                session.proxies.update(proxies or {})
                items = read_albo(page_url, max_items, session, eg)
                record_server_result(page_url)
                return items
        except requests.RequestException as exc:
            if proxies is None:
                record_server_result(page_url, exc)
            status = exc.response.status_code if exc.response is not None else None
            if status is not None and not is_retryable_status(status):
                raise NonRetryableHttpError(f"HTTP {status} from {page_url}") from exc
            if attempt == attempts:
                raise RuntimeError(f"Request failed after {attempts} attempts: {page_url}") from exc
            time.sleep(RETRY_BACKOFF_SECONDS * attempt)
    return []
