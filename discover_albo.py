"""Find Albo Pretorio pages for the comuni in feeds.json and add them as feeds.

The albo often runs on a different platform from the comune's website, so its
address is read from the homepage. Halley EG portals are derived from the news URL.
Every candidate is fetched and must contain recent notices before it is added.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import socket
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
import requests

from albo import fetch_albo_items, server_slot
from cms_detect import detect_cms
from plone_rss import ALBO_MODES, HTML_PARSER, SourceMode, USER_AGENT

INSTITUTIONAL_PROVINCES = {"Regione", "Province", "Università"}
# Siscom's firewall blocks clients that probe many of its portals (see readme).
SKIPPED_ADDRESS_PREFIXES = ("185.77.32.",)
ALBO_MAX_ITEMS = 20
MAX_AGE_DAYS = 120
MAX_CANDIDATES = 4
TITLE_PREFIX_PATTERN = re.compile(r"^(?:Novità|Notizie|News)\s+", re.I)
EG_NEWS_PATTERN = re.compile(r"/EG0/EGSCHTST\d*\.HBL\?.*\ben=(\w+)", re.I)
ALBO_LINK_PATTERN = re.compile(
    r"albo(?!ragn)|mc_p_ricerca|servizio=30\d|halleyegov|/urbi/|trasparenza-valutazione-merito", re.I
)

HYPERSIC_PATH = "/portale/albopretorio/albopretorioconsultazione.aspx"
URBI_PATH = "/urbi/progs/urp/ur1ME001.sto?w3cbt=S&DB_NAME="
# Halley entity codes of unions of comuni ("un...", "uc...", "udc..."), not of a comune.
UNION_CODE_PATTERN = re.compile(
    r"/(?:un|uc|udc)[a-z]\w*(?:/mc/|\.halleyegov\.it)", re.I
)

Candidate = tuple[str, SourceMode]


def eg_albo_url(origin: str, entity: str = "") -> str:
    """Return the entry page of a Halley EG albo."""
    suffix = f"&en={entity}" if entity else ""
    return f"{origin}/EG0/EGHOMEPAGE.HBL?ss=1&F=MC09{suffix}&freeze=1&P="


def candidate_from_link(link: str) -> Candidate | None:
    """Turn a homepage link into a supported albo URL, if its platform is known."""
    parsed = urlparse(link)
    host = (parsed.hostname or "").lower()
    path = parsed.path
    origin = f"{parsed.scheme}://{parsed.netloc}"

    if host.endswith(".halleyegov.it") or "F=MC09" in link:
        return eg_albo_url(origin), SourceMode.HALLEY_ALBO
    if "/mc/" in path and "storico" not in link.lower():
        base = path[: path.index("/mc/")]
        return f"{origin}{base}/mc/mc_p_ricerca.php", SourceMode.ALBO_HTML
    code = re.fullmatch(r"/(\w+)/index\.php", path)
    if code and re.search(r"servizio=30\d", parsed.query) and "halley" in host:
        return f"{origin}/{code.group(1)}/mc/mc_p_ricerca.php", SourceMode.ALBO_HTML
    portal = re.match(r"(/web/trasparenza\w*)(?:/|$)", path)
    if portal:
        return f"https://{parsed.netloc}{portal.group(1)}/papca-ap", SourceMode.ALBO_HTML
    if host.endswith("trasparenza-valutazione-merito.it"):
        return f"https://{parsed.netloc}/web/trasparenza/papca-ap", SourceMode.ALBO_HTML
    if "/portale/albopretorio/" in path.lower():
        base = path[: path.lower().index("/portale/albopretorio/")]
        return f"{origin}{base}{HYPERSIC_PATH}", SourceMode.ALBO_HTML
    tenant = re.match(r"/(cms\w+)/", path)
    if tenant and "hypersic" in host:
        return f"{origin}/{tenant.group(1)}{HYPERSIC_PATH}", SourceMode.ALBO_HTML
    if host == "albo.tinnvision.cloud" and (ente := re.search(r"ente=(\w+)", parsed.query)):
        return f"https://{host}/?ente={ente.group(1)}", SourceMode.ALBO_HTML
    if "/openweb/albo/" in path.lower() and "storico" not in path.lower():
        return f"{origin}/openweb/albo/albo_pretorio.php", SourceMode.ALBO_HTML
    database = re.search(r"\bDB_NAME=(\w+)", parsed.query)
    if "/urbi/" in path and database:
        return f"https://{parsed.netloc}{URBI_PATH}{database.group(1)}", SourceMode.ALBO_HTML
    if host.endswith("dgegovpa.it"):
        entity = path.strip("/").split("/")[0]
        if entity:
            return f"https://dgegovpa.it/{entity}/Albo/Albo", SourceMode.ALBO_HTML
    return None


def homepage_links(origin: str) -> list[str]:
    """Return the albo-looking links on a homepage."""
    with server_slot(origin):
        response = requests.get(origin, headers={"User-Agent": USER_AGENT}, timeout=(6, 15))
    response.raise_for_status()
    links = [
        urljoin(response.url, anchor["href"].strip())
        for anchor in BeautifulSoup(response.content, HTML_PARSER).select("a[href]")
        if ALBO_LINK_PATTERN.search(f"{anchor['href']} {anchor.get_text()}")
    ]
    return list(dict.fromkeys(links))


def discover_entry(feed: dict, cached_links: dict[str, list[str]]) -> tuple[str, dict | None]:
    """Return (status, albo feed entry) for one comune."""
    parsed = urlparse(feed["url"])
    origin = f"{parsed.scheme}://{parsed.netloc}"
    news = EG_NEWS_PATTERN.search(feed["url"])
    if news:
        candidates = [(eg_albo_url(origin, news.group(1)), SourceMode.HALLEY_ALBO)]
    else:
        host = parsed.hostname or ""
        if host not in cached_links:
            try:
                if socket.gethostbyname(host).startswith(SKIPPED_ADDRESS_PREFIXES):
                    return "skipped_siscom", None
                cached_links[host] = homepage_links(origin)
            except (OSError, requests.RequestException):
                return "homepage_unreachable", None
        links = cached_links[host]
        if not links:
            return "no_albo_link", None
        found = [candidate for link in links if (candidate := candidate_from_link(link))]
        if not feed["slug"].startswith("u"):
            found = [item for item in found if not UNION_CODE_PATTERN.search(item[0])]
        candidates = list(dict.fromkeys(found))[:MAX_CANDIDATES]
        if not candidates:
            return "unsupported_platform", None

    status = "albo_unreadable"
    cutoff = datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)
    for url, mode in candidates:
        try:
            # One page is enough to validate.
            items = fetch_albo_items(url, 1, eg=mode == SourceMode.HALLEY_ALBO, attempts=1)
        except Exception:  # noqa: BLE001 - any failure means "try the next candidate"
            continue
        # A comune that changed platform may still link its abandoned albo.
        if not items or items[0].pubDate < cutoff:
            status = "albo_stale"
            continue
        return "added", {
            "slug": f"{feed['slug']}-albo-pretorio",
            "title": f"Albo Pretorio {TITLE_PREFIX_PATTERN.sub('', feed['title'])}",
            "province": feed["province"],
            "url": url,
            "max_items": ALBO_MAX_ITEMS,
            "mode": mode.value,
            "region": feed["region"],
            "cms": detect_cms(url, mode.value),
        }
    return status, None


def main() -> None:
    """Add albo feeds for every comune that does not have one yet."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("feeds.json"))
    parser.add_argument("--output", type=Path, default=None, help="Defaults to --config.")
    parser.add_argument("--workers", type=int, default=32)
    parser.add_argument("--limit", type=int, default=None, help="Only try the first N comuni.")
    parser.add_argument("--only-eg", action="store_true", help="Only Halley EG portals.")
    parser.add_argument("--skip-eg", action="store_true", help="Skip Halley EG portals.")
    parser.add_argument("--links", type=Path, default=None, help="JSON cache of homepage links.")
    parser.add_argument("--report", type=Path, default=None, help="Write per-comune status here.")
    args = parser.parse_args()

    data = json.loads(args.config.read_text(encoding="utf-8"))
    albo_modes = {mode.value for mode in ALBO_MODES}
    slugs = {feed["slug"] for feed in data["feeds"]}
    taken_urls = {feed["url"] for feed in data["feeds"] if feed["mode"] in albo_modes}
    seen_hosts: set[str] = set()
    targets = []
    for feed in data["feeds"]:
        host = urlparse(feed["url"]).hostname or ""
        is_eg = bool(EG_NEWS_PATTERN.search(feed["url"]))
        if (
            feed["mode"] in albo_modes
            or feed["province"] in INSTITUTIONAL_PROVINCES
            or f"{feed['slug']}-albo-pretorio" in slugs
            or host in seen_hosts
            or (args.only_eg and not is_eg)
            or (args.skip_eg and is_eg)
        ):
            continue
        seen_hosts.add(host)
        targets.append(feed)
    targets = targets[: args.limit]

    cached: dict[str, list[str]] = {}
    if args.links and args.links.exists():
        cached = json.loads(args.links.read_text(encoding="utf-8"))

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        results = list(executor.map(lambda feed: discover_entry(feed, cached), targets))

    if args.links:
        args.links.write_text(json.dumps(cached, ensure_ascii=False), encoding="utf-8")

    new_by_slug: dict[str, dict] = {}
    statuses: Counter[str] = Counter()
    report = []
    for feed, (status, entry) in zip(targets, results):
        if entry is not None:
            if entry["url"] in taken_urls:
                status = "duplicate_url"
            else:
                taken_urls.add(entry["url"])
                new_by_slug[feed["slug"]] = entry
        statuses[status] += 1
        report.append({"slug": feed["slug"], "url": feed["url"], "status": status})

    merged = []
    for feed in data["feeds"]:
        merged.append(feed)
        if feed["slug"] in new_by_slug:
            merged.append(new_by_slug[feed["slug"]])
    data["feeds"] = merged
    (args.output or args.config).write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    if args.report:
        args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(targets)} comuni checked, {len(new_by_slug)} albo feeds added")
    for status, count in statuses.most_common():
        print(f"  {status:22s} {count}")


if __name__ == "__main__":
    main()
