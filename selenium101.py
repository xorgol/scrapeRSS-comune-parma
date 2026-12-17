"""Generate an RSS feed for Comune di Parma news via the Plone REST API."""

from plone_rss import ApiPrefix, FeedConfig, run_cli

COMUNE_PARMA_CONFIG = FeedConfig(
    default_url="https://www.comune.parma.it/it/novita/notizie",
    default_feed_title="Novità Comune di Parma",
    slug="comune",
    portal_types=("News Item",),
    api_prefix_order=(ApiPrefix.API, ApiPrefix.PLUS_API),
)


if __name__ == "__main__":
    run_cli(COMUNE_PARMA_CONFIG)
