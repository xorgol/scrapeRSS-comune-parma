# Italian Local Government RSS Feeds (All 20 Regions)

Config-driven RSS 2.0 feed aggregator and generator for Italian regional, provincial, university, and municipal portals, built and published automatically with **GitHub Actions + GitHub Pages** (free, no VPS or headless Chrome needed).

## Coverage & live feeds

- Interactive multi-region & per-province news viewer (filter by region, province, entity, or keyword; browse national, regional, and per-province latest timelines; copy RSS URLs; or deep-link via `?region=<slug>`, `?region=<slug>&province=<prov>`, or `?feed=<slug>`): https://xorgol.github.io/scrapeRSS-comune-parma/
- Coverage & feed health dashboard (official IndicePA vs covered comuni per province, native vs generated split, build status, last-updated timestamps, and posting frequency): https://xorgol.github.io/scrapeRSS-comune-parma/dashboard.html
- One-click nationwide OPML subscription bundle (all **6,038** configured feeds): https://xorgol.github.io/scrapeRSS-comune-parma/feeds.opml

**6,038** feeds are currently configured across **all 20 Italian regions** (covering **Regioni**, **Province & Città Metropolitane**, **Università & DSU**, and **Comuni** from IndicePA):

| Region | Feeds | Regione | Province / CM | Università / DSU | Comuni | Per-region OPML |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Lombardia | 1,255 | 0 | 7 | 6 | 1,242 | [lombardia.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/lombardia.opml) |
| Piemonte | 638 | 0 | 6 | 2 | 630 | [piemonte.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/piemonte.opml) |
| Veneto | 428 | 0 | 3 | 3 | 422 | [veneto.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/veneto.opml) |
| Campania | 401 | 2 | 1 | 5 | 393 | [campania.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/campania.opml) |
| Sicilia | 358 | 1 | 5 | 5 | 347 | [sicilia.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/sicilia.opml) |
| Emilia-Romagna | 344 | 12 | 8 | 4 | 320 | [emilia-romagna.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/emilia-romagna.opml) |
| Calabria | 304 | 1 | 0 | 1 | 302 | [calabria.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/calabria.opml) |
| Lazio | 290 | 0 | 2 | 5 | 283 | [lazio.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/lazio.opml) |
| Trentino-Alto Adige/Südtirol | 281 | 2 | 0 | 1 | 278 | [trentino-alto-adige-sudtirol.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/trentino-alto-adige-sudtirol.opml) |
| Toscana | 241 | 0 | 7 | 6 | 228 | [toscana.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/toscana.opml) |
| Abruzzo | 239 | 2 | 2 | 3 | 232 | [abruzzo.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/abruzzo.opml) |
| Sardegna | 224 | 0 | 4 | 4 | 216 | [sardegna.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/sardegna.opml) |
| Friuli-Venezia Giulia | 202 | 1 | 0 | 3 | 198 | [friuli-venezia-giulia.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/friuli-venezia-giulia.opml) |
| Puglia | 198 | 1 | 5 | 1 | 191 | [puglia.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/puglia.opml) |
| Marche | 188 | 0 | 1 | 4 | 183 | [marche.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/marche.opml) |
| Liguria | 155 | 1 | 1 | 2 | 151 | [liguria.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/liguria.opml) |
| Molise | 112 | 0 | 0 | 0 | 112 | [molise.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/molise.opml) |
| Umbria | 75 | 1 | 1 | 0 | 73 | [umbria.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/umbria.opml) |
| Valle d'Aosta/Vallée d'Aoste | 70 | 0 | 0 | 0 | 70 | [valle-d-aosta-vallee-d-aoste.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/valle-d-aosta-vallee-d-aoste.opml) |
| Basilicata | 35 | 1 | 0 | 0 | 34 | [basilicata.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/basilicata.opml) |
| **Total configured** | **6,038** | **25** | **53** | **55** | **5,905** | [feeds.opml](https://xorgol.github.io/scrapeRSS-comune-parma/feeds.opml) |

*(Note: During the Phase 5 full local build, `6,038/6,038` feeds succeeded in `9m29s` with `0` omitted across `47.41 MB` of generated static site output.)*

Breakdown across all **6,038** configured feeds by extraction mode:

- **2,875** server-rendered Bootstrap Italia / Design Comuni Italia HTML feeds (`bootstrap_html`)
- **2,710** official native RSS feeds linked directly in the viewer and OPML bundles (`native_rss`)
- **335** OpenCity Italia / OpenPA API feeds (`opencity_api`)
- **71** Lepida MyPortal REST API feeds (`myportal_api`)
- **39** WordPress REST API feeds (`wp_api`)
- **8** Plone / Volto REST API feeds (`plone_api`)

> **Why are some entities still omitted?** Closed legacy CMS portals without public RSS, REST JSON, or standard Bootstrap Italia cards (`212` in Phase 5, `357` in Phase 4, `243` in Phase 3, `136` in Phase 2 excluding FVG, `17` in FVG, `64` in Phase 1, `6` in Emilia-Romagna) and unreachable hosts during discovery (`607` in Phase 5, `126` in Phase 4, `146` in Phase 3, `106` in Phase 2, `65` in Phase 1, `5` in Emilia-Romagna) are skipped.

### Curated Emilia-Romagna highlights

- **Regione Emilia-Romagna (`Regione`, 12 feeds)**: Patrimonio Culturale (`regione.rss`) plus 11 official thematic feeds (`regione-notizie`, `regione-portale`, `regione-ambiente`, `regione-salute`, `regione-mobilita`, `regione-agricoltura`, `regione-scuola`, `regione-lavoro`, `regione-imprese`, `regione-sociale`, `regione-protezione-civile`).
- **Province & Città Metropolitana (`Province`, 8 feeds)**: Città Metropolitana di Bologna and the provinces of Ferrara, Forlì-Cesena, Modena, Parma, Ravenna, Reggio Emilia, and Rimini.
- **Università & ER.GO (`Università`, 4 feeds)**: Università di Bologna (`unibo`), Università di Ferrara (`unife.rss`), Università di Parma (`unipr.rss`), and ER.GO (`ergo`).

### Featured feeds

| Feed | Source portal | RSS URL |
| --- | --- | --- |
| Novità Comune di Parma | https://www.comune.parma.it/it/novita/notizie | https://xorgol.github.io/scrapeRSS-comune-parma/comune.rss |
| Eventi Comune di Parma | https://www.comune.parma.it/it/vivere-parma/eventi | https://xorgol.github.io/scrapeRSS-comune-parma/comune-eventi.rss |
| Novità Patrimonio Culturale Emilia-Romagna | https://patrimonioculturale.regione.emilia-romagna.it/novita/notizie | https://xorgol.github.io/scrapeRSS-comune-parma/regione.rss |
| Novità Comune di Reggio Emilia | https://www.comune.reggioemilia.it/novita/notizie | https://xorgol.github.io/scrapeRSS-comune-parma/reggio.rss |
| Novità Comune di Solignano | https://www.comune.solignano.pr.it/EG0/EGSCHTST6.HBL?en=eg260&MESSA=PUBBLICA | https://xorgol.github.io/scrapeRSS-comune-parma/solignano.rss |

---

## Generate feeds for any Italian region automatically

You can discover and publish feeds for any Italian region (or a single province) using the official IndicePA open-data dataset:

1. **Fork this repository** and enable **Settings → Pages → Build and deployment → Source: GitHub Actions**.
2. Clone your fork and install dependencies:
   ```bash
   git clone https://github.com/<your-username>/scrapeRSS-comune-parma.git
   cd scrapeRSS-comune-parma
   pip install -r requirements.txt
   ```
3. Run `discover_region.py` for one or more comma-separated regions (use `--scope comuni_only` to skip Region/Province/University portals, `--province` for a single province, or `--preserve-config feeds.json` to merge incrementally):
   ```bash
   python3 discover_region.py --region "Toscana" --output feeds.json
   # Incremental multi-region merge:
   python3 discover_region.py --region "Umbria,Marche,Toscana" --preserve-config feeds.json --output feeds.json
   # Or a single province:
   python3 discover_region.py --region "Toscana" --province FI --output feeds.json
   ```
4. Commit and push `feeds.json` to `main` — GitHub Actions builds `*.rss`, `index.html`, `feeds.opml`, and per-region `opml/*.opml` bundles hourly and publishes them at `https://<your-username>.github.io/<your-repo>/`.

---

## Add or test a single municipality manually

1. Probe any municipal news or events URL with `--test-url`:
   ```bash
   python3 build_feeds.py --test-url https://www.comune.reggioemilia.it/novita/notizie
   ```
   It prints the detected backend (`native_rss`, `plone_api`, `opencity_api`, `myportal_api`, `wp_api`, or `bootstrap_html`), sample titles, and a ready-to-paste `feeds.json` entry. For Plone events pages, pass `--portal-type Event`:
   ```bash
   python3 build_feeds.py --test-url https://www.comune.parma.it/it/vivere-parma/eventi --portal-type Event
   ```
2. Build a full local preview (`_site/*.rss`, `_site/index.html`, `_site/feeds.opml`, `_site/opml/*.opml`, `_site/viewer-data/*.json`):
   ```bash
   python3 build_feeds.py --output-dir _site --workers 40
   ```
3. The original single-feed CLI entry points still work too:
   ```bash
   python3 selenium101.py > comune.rss
   python3 selenium-regione.py -o regione.rss
   ```

### `feeds.json` reference

Required per feed: `slug` (filename stem, `a-zA-Z0-9_-`), `title`, and `url`. Optional fields:

| Field | Default | Description |
| --- | --- | --- |
| `mode` | `"auto"` | `"native_rss"`, `"plone_api"`, `"opencity_api"`, `"myportal_api"`, `"wp_api"`, `"bootstrap_html"`, or `"auto"`. |
| `feed_url` | `null` | Required when `mode` is `"native_rss"`; linked directly without scraping. |
| `province` | `""` | Two-letter province code (e.g. `"PR"`, `"RE"`) or curated group (`"Regione"`, `"Province"`, `"Università"`) in HTML/OPML. |
| `region` | `"Emilia-Romagna"` | Region name used for top-level viewer filtering, regional `latest-<slug>.json`, and `opml/<slug>.opml`. |
| `portal_types` | `["News Item"]` | Plone content types to query (e.g. `["Event"]`, `["News Item", "ExternalNews"]`). |
| `api_prefixes` | `["/++api++", "/api"]` | Order of Plone REST API prefixes to probe. |
| `path_query` | `null` | Optional Plone path filter (e.g. `"/it/novita"`). |
| `tenant` | `null` | Lepida MyPortal tenant slug for `myportal_api` (optional; inferred from HTML when omitted). |
| `wp_endpoint` | `null` | WordPress REST endpoint name for `wp_api` (e.g. `"posts"`, `"avvisi"`, `"news"`). |
| `max_items` | `30` | Maximum number of items per generated feed. |
| `language` | `"it"` | RSS `<language>` tag. |

---

## How it works & compatibility notes

- **Official RSS first (`native_rss`)**: Portals that already publish an official RSS/Atom feed (including Regione thematic channels, UniBo, ER.GO, TYPO3 `/?type=100`, ASP.NET `/files/rss/notizie.xml`, `/feed-rss` indexes, Municipium, and WordPress portals) are linked directly in `index.html` and `feeds.opml` without redundant scraping, while also generating `viewer-data/*.json` previews for the web viewer.
- **Lepida MyPortal REST API (`myportal_api`)**: Many Emilia-Romagna municipalities (plus Bologna Città Metropolitana and Provincia di Parma) run Lepida MyPortal; news items are fetched from the public MyPortal content search JSON API by `tenant`.
- **Plone / Volto REST API (`plone_api`)**: Portals exposing `@search` JSON at `/++api++/@search` or `/api/@search` return structured titles, descriptions, and UTC-normalized `pubDate`s, with API prefixes stripped from item links.
- **OpenCity Italia / OpenPA (`opencity_api`)**: Portals built on OpenCity expose recent articles via `/api/opendata/v2/content/search/...`.
- **WordPress REST API (`wp_api`)**: WordPress sites (such as Provincia di Modena and Provincia di Reggio Emilia) expose JSON posts/custom post types under `/wp-json/wp/v2/<endpoint>`.
- **Bootstrap Italia HTML fallback (`bootstrap_html`)**: Server-rendered `.card` pages (standard `.card-title` / `<a><h3 class="card-title">` wrappers, `<a class="card-title">`, Design Comuni Italia WordPress `h3/h4.title-small-semi-bold-big`, Kibernetes `.cmp-list-card-img__body-title`, and `.card-calendar` / Italian month dates) are parsed via BeautifulSoup with `?tipo=` taxonomy filters excluded and dated cards sorted newest-first (no Selenium or Chrome needed).
- **Resilient parallel builds**: `.github/workflows/publish-feeds.yml` runs every 3 hours (`15 */3 * * *`) using `--workers 40` and `--fallback-base-url`, preserving previously published feeds on transient upstream errors and tolerating single-site outages.

---

## Geo-restricted portals (`EU_PROXY_URL`)

About 500 municipal portals (mostly one Fastweb hosting network, `93.56.55.0/24`, used by many Veneto, Ferrara, Vibo Valentia, and Lecce comuni, plus a few smaller hosts) drop connections from outside Italy or Europe. GitHub-hosted runners are in the US, so these feeds time out in CI while working fine from an Italian connection. Some of them (e.g. Catania, Zagarolo) accept **Italian IPs only**.

- Such feeds carry `"geo_restricted": true` in `feeds.json`. Discovery sets the flag automatically from `GEO_RESTRICTED_NETWORKS` in `discover_region.py`; re-flag an existing config without probing with:
  ```bash
  python3 discover_region.py --retag-geo feeds.json
  ```
- When the `EU_PROXY_URL` environment variable is set (`http://user:password@host:port`), all requests to flagged hosts go through that proxy; every other feed is fetched directly.
- Without `EU_PROXY_URL`, flagged feeds skip the network entirely and use the last published copy (`--fallback-base-url`), so CI no longer waits on their timeouts.
- Connections now give up after 6 seconds (`CONNECT_TIMEOUT_SECONDS`) instead of 30, while slow responses still get the full 30-second read timeout.

### Setting up the proxy

1. Create a small Linux VM **located in Italy** (for example Oracle Cloud Always Free in the Milan region, or an Aruba Cloud VPS). Traffic is well under 1 GB per month.
2. Install tinyproxy and copy [`deploy/tinyproxy.conf`](deploy/tinyproxy.conf) and [`deploy/tinyproxy-filter`](deploy/tinyproxy-filter), replacing `CHANGE_ME` with a long random password. The config only relays to `.it` hosts and requires that password, so it is not an open proxy.
3. Open TCP port 8888 in the VM's firewall/security list.
4. Add the repository secret **Settings → Secrets and variables → Actions → `EU_PROXY_URL`** = `http://feeds:<password>@<vm-ip>:8888`.
5. Run the workflow manually; the build log prints `N geo-restricted feeds: via proxy`.

