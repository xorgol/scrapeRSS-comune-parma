# Italian Local Government RSS Feeds (All 20 Regions)

Config-driven RSS 2.0 feed aggregator and generator for Italian regional, provincial, university, and municipal portals, built and published automatically with **GitHub Actions + GitHub Pages** (free, no VPS or headless Chrome needed).

## Coverage & live feeds

- Interactive multi-region & per-province news viewer (filter by region, province, entity, or keyword; browse national, regional, and per-province latest timelines; copy RSS URLs; or deep-link via `?region=<slug>`, `?region=<slug>&province=<prov>`, or `?feed=<slug>`): https://xorgol.github.io/scrapeRSS-comune-parma/
- Coverage & feed health dashboard (official IndicePA vs covered comuni per province, native vs generated split, platform/CMS breakdown, build status, last-updated timestamps, and posting frequency): https://xorgol.github.io/scrapeRSS-comune-parma/dashboard.html
- One-click nationwide OPML subscription bundle (all **7,018** news feeds): https://xorgol.github.io/scrapeRSS-comune-parma/feeds.opml
- Albo Pretorio (official notices) OPML bundle, kept separate from the news (**3,932** comuni): https://xorgol.github.io/scrapeRSS-comune-parma/albo-pretorio.opml

**7,018** news feeds are currently configured across **all 20 Italian regions** (covering **Regioni**, **Province & Città Metropolitane**, **Università & DSU**, and **Comuni** from IndicePA):

| Region | Feeds | Regione | Province / CM | Università / DSU | Comuni | Per-region OPML |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Lombardia | 1,437 | 0 | 8 | 6 | 1,423 | [lombardia.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/lombardia.opml) |
| Piemonte | 751 | 0 | 6 | 2 | 743 | [piemonte.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/piemonte.opml) |
| Veneto | 547 | 0 | 5 | 3 | 539 | [veneto.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/veneto.opml) |
| Campania | 483 | 2 | 2 | 5 | 474 | [campania.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/campania.opml) |
| Sicilia | 381 | 1 | 5 | 5 | 370 | [sicilia.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/sicilia.opml) |
| Emilia-Romagna | 351 | 12 | 8 | 4 | 327 | [emilia-romagna.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/emilia-romagna.opml) |
| Calabria | 342 | 1 | 0 | 2 | 339 | [calabria.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/calabria.opml) |
| Sardegna | 342 | 0 | 4 | 4 | 334 | [sardegna.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/sardegna.opml) |
| Lazio | 338 | 0 | 2 | 5 | 331 | [lazio.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/lazio.opml) |
| Trentino-Alto Adige/Südtirol | 281 | 2 | 0 | 1 | 278 | [trentino-alto-adige-sudtirol.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/trentino-alto-adige-sudtirol.opml) |
| Toscana | 273 | 0 | 7 | 6 | 260 | [toscana.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/toscana.opml) |
| Abruzzo | 271 | 2 | 2 | 3 | 264 | [abruzzo.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/abruzzo.opml) |
| Puglia | 225 | 1 | 5 | 2 | 217 | [puglia.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/puglia.opml) |
| Marche | 221 | 0 | 2 | 4 | 215 | [marche.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/marche.opml) |
| Friuli-Venezia Giulia | 203 | 1 | 0 | 3 | 199 | [friuli-venezia-giulia.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/friuli-venezia-giulia.opml) |
| Liguria | 180 | 1 | 1 | 2 | 176 | [liguria.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/liguria.opml) |
| Molise | 130 | 0 | 1 | 0 | 129 | [molise.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/molise.opml) |
| Basilicata | 103 | 1 | 0 | 0 | 102 | [basilicata.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/basilicata.opml) |
| Umbria | 89 | 1 | 1 | 0 | 87 | [umbria.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/umbria.opml) |
| Valle d'Aosta/Vallée d'Aoste | 70 | 0 | 0 | 0 | 70 | [valle-d-aosta-vallee-d-aoste.opml](https://xorgol.github.io/scrapeRSS-comune-parma/opml/valle-d-aosta-vallee-d-aoste.opml) |
| **Total configured** | **7,018** | **25** | **59** | **57** | **6,877** | [feeds.opml](https://xorgol.github.io/scrapeRSS-comune-parma/feeds.opml) |

*(Note: During the Phase 5 full local build, `6,038/6,038` feeds succeeded in `9m29s` with `0` omitted across `47.41 MB` of generated static site output.)*

Breakdown across all **7,018** configured news feeds by extraction mode:

- **3,571** server-rendered Bootstrap Italia / Design Comuni Italia HTML feeds (`bootstrap_html`)
- **2,901** official native RSS feeds linked directly in the viewer and OPML bundles (`native_rss`)
- **336** OpenCity Italia / OpenPA API feeds (`opencity_api`)
- **159** Lepida MyPortal REST API feeds (`myportal_api`)
- **43** WordPress REST API feeds (`wp_api`)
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
   # Probe only comuni that still have no feed, and list why the rest failed:
   python3 discover_region.py --region all --scope comuni_only --preserve-config feeds.json --preserve-mode missing_only --output feeds.json --report unresolved.json
   ```
   Discovery probes at most 3 portals per server at a time: shared hosting platforms (e.g. Siscom, ~500 comuni on two servers) block clients that send too many requests.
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
| `mode` | `"auto"` | `"native_rss"`, `"plone_api"`, `"opencity_api"`, `"myportal_api"`, `"wp_api"`, `"bootstrap_html"`, `"halley_albo"`, `"albo_html"`, or `"auto"`. |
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
| `geo_restricted` | `false` | Fetch through `EU_PROXY_URL` (set by discovery, see below). |
| `cms` | inferred | Platform / vendor shown on the dashboard (e.g. `"Halley"`, `"Municipium (Maggioli)"`). Set by discovery; when omitted the build infers it from the URL alone. |

---

## How it works & compatibility notes

### Albo Pretorio (official notices)

**3,932** comuni also have an Albo Pretorio feed (`<slug>-albo-pretorio.rss`) with their determine, delibere, ordinanze and avvisi. These feeds have their own OPML bundle and stay out of the viewer's "latest" lists, `feeds.opml` and the regional OPML files.

| Albo platform | Feeds |
| --- | ---: |
| Halley | 2,096 |
| JCityGov (Maggioli) | 838 |
| Hypersic (APKAPPA) | 409 |
| Urbi (PA Digitale) | 246 |
| OpenWeb | 201 |
| dgegovpa.it | 82 |
| TINN | 60 |

- `halley_albo` reads Halley EG portals through their session commands; `albo_html` reads the other platforms' server-rendered lists. Both live in [`albo.py`](albo.py) and are never auto-detected.
- Each feed carries the 20 most recent notices. Platforms without permalinks (Halley EG, dgegovpa.it, Hypersic, TINN, Urbi) link to the albo page, with a fragment that keeps each item unique.
- **Unofficial copies**: only the comune's own albo is authoritative, and every feed's description says so.
- **Personal data**: every notice stays in the feed, so numbering matches the official list. For types that usually name private people (marriage banns, citizenship, service of documents, name changes, untraceable residents, conscription lists, ...), and for subjects containing "Sig."/"Sig.ra", a tax code or similar, the subject is replaced with "Oggetto disponibile sull'albo ufficiale"; only the number, type, dates and link are kept. This works on patterns, so names can still appear in ordinary acts, e.g. a payment to a professional.
- Urbi also lists expired notices; those are left out.
- At most 6 sessions run against one server at a time, because a few vendor servers host most albi.
- To look for more albi (existing entries are kept):
  ```bash
  python3 discover_albo.py --links albo-links.json --report albo-report.json
  python3 discover_region.py --retag-geo feeds.json
  ```
  It reads the albo link from each homepage and only adds an albo with a notice from the last 120 days. Siscom portals are skipped. Not supported yet: Kibernetes, Siscom "Saturn", Asmenet, Albotelematico (Trentino) and the FVG regional albo.

### Platform (CMS) detection

The dashboard's **By Platform** tab groups feeds by the CMS or vendor behind each portal. [`cms_detect.py`](cms_detect.py) infers it without fetching anything, in this order:

1. The extraction mode, when it pins the platform (`opencity_api`, `myportal_api`, `wp_api`, `plone_api`).
2. Distinctive URL patterns, e.g. `/EG0/EGSCHTST0.HBL` (Halley), `/it/news/feed` (Municipium), `/it-it/feed-rss/` (ComWeb), `/RSSNews` (Siscom), `/pageicardext/` (Wemapp).
3. Hosting networks dedicated to one vendor, e.g. Halley's own ranges or Genesys Informatica's.
4. Weak URL hints, e.g. `/feed/` for WordPress and `/rss.xml` for Drupal.

The rules come from fingerprinting sample homepages (meta generator, footer credits, RIPE registrant), so treat the result as a best guess; anything no rule matches is `Unidentified` (about 3% of feeds). Discovery stores the result in each entry's `cms` field. To refresh it, together with `geo_restricted`, from DNS only:

```bash
python3 discover_region.py --retag-geo feeds.json
```

- **Official RSS first (`native_rss`)**: Portals that already publish an official RSS/Atom feed (including Regione thematic channels, UniBo, ER.GO, TYPO3 `/?type=100`, ASP.NET `/files/rss/notizie.xml`, `/feed-rss` indexes, Municipium, and WordPress portals) are linked directly in `index.html` and `feeds.opml` without redundant scraping, while also generating `viewer-data/*.json` previews for the web viewer.
- **Lepida MyPortal REST API (`myportal_api`)**: Many Emilia-Romagna municipalities (plus Bologna Città Metropolitana and Provincia di Parma) run Lepida MyPortal; news items are fetched from the public MyPortal content search JSON API by `tenant`.
- **Plone / Volto REST API (`plone_api`)**: Portals exposing `@search` JSON at `/++api++/@search` or `/api/@search` return structured titles, descriptions, and UTC-normalized `pubDate`s, with API prefixes stripped from item links.
- **OpenCity Italia / OpenPA (`opencity_api`)**: Portals built on OpenCity expose recent articles via `/api/opendata/v2/content/search/...`.
- **WordPress REST API (`wp_api`)**: WordPress sites (such as Provincia di Modena and Provincia di Reggio Emilia) expose JSON posts/custom post types under `/wp-json/wp/v2/<endpoint>`.
- **Bootstrap Italia HTML fallback (`bootstrap_html`)**: Server-rendered `.card` and Bootstrap Italia 2 `<article class="it-card">` pages, Wemapp PA `/pageicardext/` card views (standard `.card-title` / `<a><h3 class="card-title">` wrappers, `<a class="card-title">`, Design Comuni Italia WordPress `h3/h4.title-small-semi-bold-big`, Kibernetes `.cmp-list-card-img__body-title`, and `.card-calendar` / Italian month dates) are parsed via BeautifulSoup with `?tipo=` taxonomy filters excluded and dated cards sorted newest-first (no Selenium or Chrome needed).
- **Resilient parallel builds**: `.github/workflows/publish-feeds.yml` runs every 3 hours (`15 */3 * * *`) using `--workers 40` and `--fallback-base-url`, preserving previously published feeds on transient upstream errors and tolerating single-site outages.
- **Unresponsive servers**: a few vendor servers host hundreds of portals each. After 10 connection failures in a row on one server (address and port), the build stops trying it for that run, reuses the previously published copies, and logs a warning. HTTP errors do not count, and certificate errors are ignored.

---

## Geo-blocked public portals (`EU_PROXY_URL`)

### The problem

**508 Italian public administrations** (as of December 2026) run official websites that refuse connections from outside Italy or Europe. From an Italian connection they load instantly. From the United States, Canada, or Asia, which includes GitHub's hosted CI runners, the connection simply times out.

These are public information sites: news, notices, deadlines, and events that residents are entitled to read. Geo-blocking them locks out Italian citizens living abroad (AIRE), anyone travelling, foreign residents and researchers, and the feed readers, archives, and aggregators people use to follow them. It does little against attackers, who can rent an Italian server or VPN for a few euros a month. If you run, commission, or administer one of these sites, please remove the country filter.

### Who blocks

Measured with [check-host.net](https://check-host.net) probes from Italy, the Netherlands, and the US, and confirmed by every GitHub Actions build failing on exactly the same sites.

| Hosting network | Registered as (RIPE whois) | Portals | Reachable from | Notes |
| --- | --- | ---: | --- | --- |
| `93.56.55.0/24` | FASTWEB-Boxxapps, "Boxxapps public subnet" | 396 | Europe only | WordPress "Design Comuni" sites. In a sample of 40, the footer **Credits** link points to Halley Veneto (28), Halley Sardegna (4), Immedia S.p.A. (4), and SVIC (4). Tresignana is one of these. |
| `92.223.222.0/24` | FASTWEB-WE-COM, "WE-COM public subnet" | 73 | **Italy only** | Zagarolo, Bronte, Licata, Naro, Pontinia, … (WordPress on Plesk) |
| `217.147.144.0/22` | INVA-NET, IN.VA. S.p.A. (Valle d'Aosta in-house IT company) | 30 | Europe only | Valle d'Aosta comuni (Courmayeur, Charvensod, Champdepraz, …) |
| `195.231.87.0/24` | ARUBA-NET, Aruba S.p.A. Cloud Services | 5 | Europe only | Vobbia, Arquata Scrivia, … |
| `95.157.78.56` | CDLAN SpA | 2 | **Italy only** | Comune di Lago (Drupal, BBS srl) |
| `81.126.137.47` | INTERBUSINESS datacenter (TIM) | 1 | **Italy only** | Comune di Catania |
| `193.43.173.250` | RAFVG-NET, Regione Autonoma Friuli Venezia Giulia | 1 | Europe only | Comune di Lignano Sabbiadoro (Plone) |

"Europe only" means that Italian and Dutch probes loaded the page while US probes timed out (or, for Vobbia, got `403 Forbidden`). "Italy only" means the Dutch probe timed out too. Other networks were checked from a single sample site each.

A few portals also fail in CI but are **not** geo-blocked, so they are not listed here: Bari and Rimini were unreachable or returned 403 everywhere, and Lodi, Lissone, and Ivrea block automated clients at random from every country (CloudFront).

The full list of geo-blocking administrations, by region and province:

<details><summary><b>Veneto</b> (240)</summary>

- **BL** (7): Alpago, Arsie', Fonzaso, La Valle Agordina, Lamon, Ospitale di Cadore, Ponte nelle Alpi
- **PD** (58): Agna, Anguillara Veneta, Arqua Petrarca, Baone, Barbona, Battaglia Terme, Borgo Veneto, Borgoricco, Brugine, Campo San Martino, Campodoro, Camposampiero, Candiana, Casale di Scodosia, Casalserugo, Castelbaldo, Cinto Euganeo, Curtarolo, Due Carrare, Fontaniva, Galliera Veneta, Galzignano Terme, Gazzo, Grantorto, Legnaro, Limena, Lozzo Atestino, Masera' di Padova, Masi, Massanzago, Megliadino San Vitale, Merlara, Monselice, Montegrotto Terme, Pernumia, Piacenza D'Adige, Ponso, Ponte San Nicolo', Rovolon, Saccolongo, San Giorgio In Bosco, San Martino di Lupari, San Pietro In Gu, San Pietro Viminario, Sant'Elena, Sant'Urbano, Santa Caterina d'Este, Saonara, Selvazzano Dentro, Teolo, Torreglia, Tribano, Veggiano, Villa del Conte, Villa Estense, Villafranca Padovana, Villanova di Camposampiero, Vo'
- **RO** (23): Badia Polesine, Bergantino, Bosaro, Calto, Castelmassa, Castelnovo Bariano, Ceneselli, Costa di Rovigo, Ficarolo, Fiesso Umbertiano, Frassinelle Polesine, Fratta Polesine, Gaiba, Giacciano Con Baruchella, Lusia, Pettorazza Grimani, Pincara, Porto Tolle, Salara, Stienta, Taglio di Po, Trecenta, Villanova Marchesana
- **TV** (38): Borso del Grappa, Casale sul Sile, Casier, Castelcucco, Castello di Godego, Cavaso del Tomba, Cessalto, Codogne', Colle Umberto, Cordignano, Crocetta del Montello, Farra di Soligo, Fonte, Giavera del Montello, Gorgo al Monticano, Istrana, Monfumo, Moriago della Battaglia, Nervesa della Battaglia, Pederobba, Pieve del Grappa, Pieve di Soligo, Possagno, Preganziol, Quinto di Treviso, Refrontolo, Riese Pio X, Salgareda, San Biagio di Callalta, San Fior, San Pietro di Feletto, San Zenone degli Ezzelini, Segusino, Sernaglia della Battaglia, Valdobbiadene, Vedelago, Volpago del Montello, Zero Branco
- **VE** (16): Campagna Lupia, Campolongo Maggiore, Camponogara, Caorle, Ceggia, Cinto Caomaggiore, Fossalta di Piave, Fossalta di Portogruaro, Gruaro, Marcon, Meolo, Musile di Piave, Noale, San Stino di Livenza, Teglio Veneto, Torre di Mosto
- **VI** (57): Agugliaro, Albettone, Alonte, Arsiero, Asiago, Bolzano Vicentino, Brendola, Brogliano, Caldogno, Caltrano, Calvene, Camisano Vicentino, Carre', Chiuppano, Cogollo del Cengio, Cornedo Vicentino, Creazzo, Crespadoro, Dueville, Fara Vicentino, Foza, Gallio, Grumolo delle Abbadesse, Isola Vicentina, Laghi, Lastebasse, Lonigo, Lugo di Vicenza, Lusiana Conco, Marano Vicentino, Montegalda, Montegaldella, Montorso Vicentino, Nogarole Vicentino, Nove, Pedemonte, Pianezze, Pove del Grappa, Pozzoleone, Roana, Rossano Veneto, Rotzo, Salcedo, Sandrigo, Sarcedo, Sarego, Solagna, Sovizzo, Tonezza del Cimone, Torri di Quartesolo, Trissino, Val Liona, Valbrenta, Valdastico, Zermeghedo, Zovencedo, Zugliano
- **VR** (41): Albaredo D'Adige, Belfiore, Bevilacqua, Buttapietra, Caldiero, Castel D'Azzano, Castelnuovo del Garda, Colognola ai Colli, Concamarise, Erbe', Erbezzo, Ferrara di Monte Baldo, Gazzo Veronese, Illasi, Lazise, Legnago, Mezzane di Sotto, Minerbe, Negrar di Valpolicella, Nogara, Oppeano, Pastrengo, Pescantina, Povegliano Veronese, Pressana, Rivoli Veronese, Ronco all'Adige, Rovere Veronese, Roveredo di Gua', Salizzole, San Mauro di Saline, San Pietro di Morubio, San Pietro In Cariano, Sanguinetto, Sant'anna D'Alfaedo, Soave, Sona, Terrazzo, Veronella, Zevio, Zimella

</details>

<details><summary><b>Sardegna</b> (51)</summary>

- **CA** (17): Armungia, Decimoputzu, Elmas, Gesico, Goni, Monastir, Nuraminis, Samatzai, Sant'Andrea Frius, Selegas, Senorbi', Serdiana, Serri, Siurgus Donigala, Suelli, Villa San Pietro, Villasimius
- **CI** (7): Domusnovas, Musei, Nuxis, Perdaxius, Piscinas, Sant'Anna Arresi, Villamassargia
- **NU** (1): Ottana
- **OG** (1): Ilbono
- **OR** (8): Ales, Asuni, Morgongiori, Narbolia, Norbello, Nurachi, Paulilatino, Seneghe
- **OT** (2): Aggius, Badesi
- **SS** (7): Bono, Bulzi, Cheremule, Codrongianos, Nulvi, Tergu, Tula
- **VS** (8): Barumini, Collinas, Gesturi, Samassi, San Gavino Monreale, Segariu, Siddi, Villanovaforru

</details>

<details><summary><b>Sicilia</b> (49)</summary>

- **AG** (4): Favara, Licata, Naro, Villafranca Sicula
- **CL** (7): Marianopoli, Milena, Montedoro, Sommatino, Sutera, Vallelunga Pratameno, Villalba
- **CT** (9): Aci Bonaccorsi, Adrano, Bronte, Camporotondo Etneo, Catania, Linguaglossa, Raddusa, Riposto, Santa Venerina
- **EN** (1): Villarosa
- **ME** (9): Cesaro', Ficarra, Francavilla di Sicilia, Montagnareale, Roccella Valdemone, San Marco d'Alunzio, San Teodoro - Sicilia, Sant'Agata di Militello, Tortorici
- **PA** (14): Balestrate, Bolognetta, Casteldaccia, Castellana Sicula, Cefala' Diana, Cerda, Chiusa Sclafani, Contessa Entellina, Corleone, Godrano, Isola delle Femmine, Marineo, San Mauro Castelverde, Ventimiglia di Sicilia
- **SR** (3): Carlentini, Ferla, Priolo Gargallo
- **TP** (2): Castellammare del Golfo, Santa Ninfa

</details>

<details><summary><b>Lazio</b> (40)</summary>

- **FR** (6): Castelnuovo Parano, Colle San Magno, Filettino, Ripi, Serrone, Vico nel Lazio
- **LT** (4): Bassiano, Fondi, Pontinia, Sonnino
- **RI** (6): Contigliano, Morro Reatino, Orvinio, Poggio Moiano, Pozzaglia Sabina, Rieti
- **RM** (13): Campagnano di Roma, Capranica Prenestina, Casape, Licenza, Mandela, Montelibretti, Morlupo, Nerola, Palombara Sabina, Rocca di Cave, San Gregorio da Sassola, Santa Marinella, Zagarolo
- **VT** (11): Caprarola, Castel Sant'Elia, Civita Castellana, Corchiano, Gallese, Montalto di Castro, Monte Romano, Soriano nel Cimino, Sutri, Vejano, Viterbo

</details>

<details><summary><b>Valle d'Aosta/Vallée d'Aoste</b> (30)</summary>

- **AO** (30): Allein, Aymavilles, Brissogne, Champdepraz, Charvensod, Cogne, Courmayeur, Donnas, Emarese, Fenis, Gignod, Gressan, Introd, Jovencan, Montjovet, Morgex, Nus, Pollein, Pont-Saint-Martin, Pre'-saint-didier, Quart, Saint-Marcel, Saint-nicolas, Sarre, Valgrisenche, Valpelline, Valsavarenche, Valtournenche, Verres, Villeneuve

</details>

<details><summary><b>Friuli-Venezia Giulia</b> (26)</summary>

- **PN** (2): Fontanafredda, Sesto al Reghena
- **UD** (24): Amaro, Bagnaria Arsa, Bertiolo, Castions di Strada, Cavazzo Carnico, Coseano, Flaibano, Lignano Sabbiadoro, Lusevera, Magnano In Riviera, Manzano, Moruzzo, Nimis, Porpetto, Povoletto, Pulfero, Reana del Rojale, Remanzacco, Rive D'Arcano, San Leonardo, Taipana, Talmassons, Tolmezzo, Verzegnis

</details>

<details><summary><b>Puglia</b> (25)</summary>

- **BA** (1): Alberobello
- **BR** (1): Torchiarolo
- **LE** (23): Alessano, Aradeo, Calimera, Cannole, Casarano, Castrignano Del Capo, Copertino, Corigliano d'otranto, Diso, Galatone, Giuggianello, Lizzanello, Maglie, Matino, Melpignano, Miggiano, Montesano Salentino, Muro Leccese, Sanarica, Sannicola, Secli', Spongano, Supersano

</details>

<details><summary><b>Calabria</b> (15)</summary>

- **CS** (3): Amantea, Castrolibero, Lago
- **CZ** (1): Botricello
- **KR** (2): Melissa, Petilia Policastro
- **RC** (3): Bianco, Calanna, Laganadi
- **VV** (6): Francica, Nardodipace, Nicotera, Rombiolo, Serra San Bruno, Zambrone

</details>

<details><summary><b>Emilia-Romagna</b> (11)</summary>

- **FE** (11): Bondeno, Copparo, Goro, Jolanda di Savoia, Lagosanto, Mesola, Poggio Renatico, Riva del Po, Terre del Reno, Tresignana, Vigarano Mainarda

</details>

<details><summary><b>Umbria</b> (9)</summary>

- **PG** (2): Fratta Todina, Tuoro sul Trasimeno
- **TR** (7): Acquasparta, Baschi, Fabro, Ficulle, Monteleone d'Orvieto, Parrano, Porano

</details>

<details><summary><b>Toscana</b> (5)</summary>

- **FI** (1): Marradi
- **GR** (1): Orbetello
- **LI** (1): Capraia Isola
- **LU** (2): Borgo a Mozzano, Camporgiano

</details>

<details><summary><b>Liguria</b> (3)</summary>

- **GE** (2): Ronco Scrivia, Vobbia
- **SV** (1): Carcare

</details>

<details><summary><b>Piemonte</b> (2)</summary>

- **AL** (1): Arquata Scrivia
- **TO** (1): Burolo

</details>

<details><summary><b>Campania</b> (1)</summary>

- **NA** (1): Torre del Greco

</details>

<details><summary><b>Lombardia</b> (1)</summary>

- **MN** (1): Schivenoglia

</details>

The list is generated from the `"geo_restricted": true` entries in [`feeds.json`](feeds.json). If a portal lifts its block, or moves to another host, remove its network from `GEO_RESTRICTED_NETWORKS` in [`discover_region.py`](discover_region.py) (or re-run `--retag-geo`) so it is fetched directly again.

### How the build handles them

- Affected feeds carry `"geo_restricted": true` in `feeds.json`. Discovery sets the flag automatically when a portal's host resolves into `GEO_RESTRICTED_NETWORKS`. To re-flag an existing config (this also refreshes each entry's `cms`) without probing anything:
  ```bash
  python3 discover_region.py --retag-geo feeds.json
  ```
- When the `EU_PROXY_URL` environment variable is set (`http://user:password@host:port`), every request to a flagged host goes through that proxy. All other feeds are still fetched directly.
- When `EU_PROXY_URL` is not set, flagged feeds skip the network entirely and reuse their last published copy (`--fallback-base-url`). A flagged feed that has never been published is omitted until a proxy is configured.
- For every host, connections give up after 6 seconds (`CONNECT_TIMEOUT_SECONDS`) instead of 30, while slow responses still get the full 30-second read timeout.

### Setting up the proxy

The proxy **must be in Italy**: some of the portals above accept Italian IP addresses only. Traffic is tiny (about 500 pages, 8 builds a day: well under 1 GB per month).

1. **Create a small Linux VM in Italy.** For example, Oracle Cloud Always Free in the Milan region (`eu-milan-1`), or an Aruba Cloud VPS. Ubuntu 22.04 or later ships tinyproxy 1.11, which this config needs.
2. **Install tinyproxy** and copy the two files from [`deploy/`](deploy/):
   ```bash
   sudo apt install -y tinyproxy
   sudo cp deploy/tinyproxy.conf /etc/tinyproxy/tinyproxy.conf
   sudo cp deploy/tinyproxy-filter /etc/tinyproxy/filter
   ```
3. **Set a password.** Replace `CHANGE_ME` in `/etc/tinyproxy/tinyproxy.conf` with a long random value (`openssl rand -hex 24`), then `sudo systemctl restart tinyproxy`. The config requires this password and only relays to `.it` hosts on ports 80/443, so it cannot be used as an open proxy.
4. **Open TCP port 8888.** Do this in the provider's firewall (on Oracle Cloud: the subnet's security list *and* the VM's own `iptables` rules). GitHub's runner IPs change constantly, so rely on the password rather than an IP allow-list.
5. **Test it from a machine outside Italy** (or just from anywhere, to check the password):
   ```bash
   curl -sS -o /dev/null -w '%{http_code}\n' -x 'http://feeds:<password>@<vm-ip>:8888' https://www.comune.tresignana.fe.it/novita/
   ```
   `200` means it works. `407` means a wrong password. `403` means the target host was refused by the filter.
6. **Add the repository secret.** Under **Settings → Secrets and variables → Actions**, create `EU_PROXY_URL` = `http://feeds:<password>@<vm-ip>:8888`.
7. **Run the workflow** (**Actions → Publish RSS feeds to GitHub Pages → Run workflow**). The build log should print `508 geo-restricted feeds: via proxy`, and the formerly missing feeds (such as `tresignana.rss`) should appear on the site.
