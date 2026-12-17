"""Generate an RSS feed for Patrimonio Culturale Emilia-Romagna news via the Plone REST API."""

from plone_rss import ApiPrefix, FeedConfig, run_cli

REGIONE_ER_CONFIG = FeedConfig(
    default_url="https://patrimonioculturale.regione.emilia-romagna.it/novita/notizie",
    default_feed_title="Novità Patrimonio Culturale Emilia-Romagna",
    slug="regione",
    portal_types=("News Item", "ExternalNews"),
    api_prefix_order=(ApiPrefix.PLUS_API, ApiPrefix.API),
)


if __name__ == "__main__":
    run_cli(REGIONE_ER_CONFIG)
