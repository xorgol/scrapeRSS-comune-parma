"""Identify the CMS / vendor platform behind a feed from its URL and hosting IP.

Rules were derived by fingerprinting sample homepages of each URL pattern and
hosting cluster (meta generator, footer credits, linked vendor domains, RIPE
registrant). Strong URL patterns win; then the hosting network; then weak URL
patterns (e.g. ``/feed/`` is almost always WordPress).
"""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

UNIDENTIFIED = "Unidentified"

# Feed modes that pin the platform on their own.
MODE_CMS = {
    "opencity_api": "OpenCity Italia",
    "myportal_api": "Lepida MyPortal",
    "wp_api": "WordPress",
    "plone_api": "Plone",
    "halley_albo": "Halley",
}

# (regex on URL path, CMS) checked before the hosting network.
STRONG_PATH_RULES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.I), cms)
    for pattern, cms in (
        (r"/EG\d+/EGSCHTST\d+\.HBL$", "Halley"),
        (r"/po/elenco_news\.php$", "Halley"),
        (r"/mc/mc_p_ricerca\.php$", "Halley"),
        (r"/papca-ap$", "JCityGov (Maggioli)"),
        (r"^/openweb/albo/", "OpenWeb"),
        (r"^/urbi/progs/", "Urbi (PA Digitale)"),
        (r"/portale/albopretorio/", "Hypersic (APKAPPA)"),
        (r"^/[^/]+/Albo/Albo$", "dgegovpa.it"),
        (r"^/it/(news|eventi)/feed/?$", "Municipium (Maggioli)"),
        (r"^/it/menu/news/?$", "Municipium (Maggioli)"),
        (r"^/it-it/feed-rss/", "ComWeb (ePublic)"),
        (r"^/RSSNews$", "Siscom"),
        (r"^/home/(novita|notizie-eventi/notizie)\.html$", "Kibernetes"),
        (r"^/system/web/rss\.ashx$", "GEM2GO"),
        (r"^/pagina\d+_novit", "ISWEB"),
        (r"^/ita/novita/elenco_news\.aspx$", "PA Digitale"),
        (r"^/pageicardext/", "Wemapp"),
        (r"^/feed/\d+/it/?$", "Regione FVG portal"),
        (r"^/pagina/novita$", "IDEA Sistemi (Bolt)"),
        (r"^/servizi/feed/ExpRSS_servizio\.aspx$", "Ai4Smartcity"),
    )
)

# Hosting networks dedicated to one platform.
NETWORK_CMS: tuple[tuple[ipaddress.IPv4Network, str], ...] = tuple(
    (ipaddress.ip_network(net), cms)
    for net, cms in (
        ("185.199.48.0/24", "Halley"),
        ("195.78.210.0/24", "Halley"),
        ("151.11.50.0/24", "ComWeb (ePublic)"),
        ("195.231.24.148/32", "MyCity"),
        ("99.80.82.0/24", "OpenCity Italia"),
        ("99.81.25.0/24", "OpenCity Italia"),
        ("185.105.240.142/32", "OpenCity Italia"),
        ("217.64.201.219/32", "Kibernetes"),
        ("193.43.177.235/32", "Regione FVG portal"),
        ("20.107.132.93/32", "GEM2GO"),
        ("89.31.72.0/24", "Genesys Informatica"),
        ("89.31.73.0/24", "Genesys Informatica"),
        ("89.31.79.0/24", "Genesys Informatica"),
        ("34.149.107.255/32", "Municipium (Maggioli)"),
        ("34.120.51.25/32", "Municipium (Maggioli)"),
        ("34.36.220.202/32", "Municipium (Maggioli)"),
        ("34.54.226.205/32", "Municipium (Maggioli)"),
        ("34.8.63.202/32", "Municipium (Maggioli)"),
        ("194.21.33.169/32", "TYPO3"),
        ("95.110.247.82/32", "Joomla (Studio K)"),
        ("77.83.67.0/24", "CKube (CSC)"),
        ("57.131.7.98/32", "PA Digitale"),
        ("62.149.192.223/32", "Wemapp"),
        ("213.171.166.0/24", "ISWEB"),
        ("185.77.32.197/32", "Siscom"),
        ("185.77.32.227/32", "Siscom"),
        ("15.161.77.0/24", "io-Comune (Drupal)"),
        ("93.56.55.0/24", "WordPress"),
    )
)

# (regex on URL path, CMS) used only when nothing above matched.
WEAK_PATH_RULES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.I), cms)
    for pattern, cms in (
        (r"/feed/?$", "WordPress"),
        (r"^/novita/$", "WordPress"),
        (r"^/(tipo_notizia|tipi_notizia|tipologia-notizie)/", "WordPress"),
        (r"^/rss\.xml$", "Drupal"),
    )
)


def detect_cms(url: str, mode: str, ip: str | None = None) -> str:
    """Return the platform name for a feed, or UNIDENTIFIED."""
    if mode in MODE_CMS:
        return MODE_CMS[mode]
    parsed = urlparse(url)
    if parsed.hostname == "albo.tinnvision.cloud":
        return "TINN"
    path = parsed.path or "/"
    for pattern, cms in STRONG_PATH_RULES:
        if pattern.search(path):
            return cms
    if ip:
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            addr = None
        if addr is not None:
            for network, cms in NETWORK_CMS:
                if addr in network:
                    return cms
    for pattern, cms in WEAK_PATH_RULES:
        if pattern.search(path):
            return cms
    return UNIDENTIFIED
