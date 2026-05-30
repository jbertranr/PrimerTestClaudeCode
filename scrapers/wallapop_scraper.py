import hashlib
import logging
from dataclasses import dataclass, field
from typing import List, Optional

import httpx

from scrapers.utils import random_sleep, async_retry

logger = logging.getLogger(__name__)

WALLAPOP_SEARCH_URL = "https://api.wallapop.com/api/v3/general/search"
WALLAPOP_ITEM_BASE = "https://es.wallapop.com/item"

_CONDITION_LABELS = {
    "as_good_as_new": "Like new",
    "good": "Good",
    "fair": "Fair",
    "has_given_what_had_to_give": "For parts",
}


@dataclass
class WallapopListing:
    title: str
    price: float
    currency: str
    location: str
    seller_name: str
    seller_type: str        # "individual" or "professional"
    seller_reviews: int
    seller_score: float
    url: str
    description: str
    condition: str
    listing_id: str = field(default="")

    def __post_init__(self):
        if not self.listing_id:
            raw = f"{self.title}|{self.seller_name}|{self.url}"
            self.listing_id = hashlib.sha256(raw.encode()).hexdigest()[:16]

    def __repr__(self):
        return (
            f"<WallapopListing {self.title!r} "
            f"@ {self.price:.2f} {self.currency} — {self.location} "
            f"by {self.seller_name} ({self.seller_type}, {self.seller_reviews} reviews)>"
        )


class WallapopScraper:
    """Scrapes Wallapop marketplace listings via their public search API."""

    PAGE_SIZE = 40

    def __init__(
        self,
        query: str,
        *,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        max_results: int = 40,
        latitude: float = 40.4165,
        longitude: float = -3.7026,
        country: str = "es",
        order_by: str = "newest",
    ):
        self.query = query
        self.min_price = min_price
        self.max_price = max_price
        self.max_results = max_results
        self.latitude = latitude
        self.longitude = longitude
        self.country = country
        self.order_by = order_by

    async def scrape(self) -> List[WallapopListing]:
        listings: List[WallapopListing] = []
        start = 0

        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            while len(listings) < self.max_results:
                batch = await self._fetch_page(client, start)
                if not batch:
                    break
                listings.extend(batch)
                if len(batch) < self.PAGE_SIZE:
                    break
                start += self.PAGE_SIZE
                await random_sleep(1.0, 2.5)

        logger.info("Wallapop: found %d listings for %r", len(listings), self.query)
        return listings[: self.max_results]

    @async_retry(max_attempts=3, delay=2.0)
    async def _fetch_page(self, client: httpx.AsyncClient, start: int) -> List[WallapopListing]:
        params: dict = {
            "keywords": self.query,
            "filters_source": "search_box",
            "order_by": self.order_by,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "country_code": self.country,
            "start": start,
            "step": self.PAGE_SIZE,
        }
        if self.min_price is not None:
            params["min_sale_price"] = int(self.min_price * 100)
        if self.max_price is not None:
            params["max_sale_price"] = int(self.max_price * 100)

        headers = {
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
            "DeviceOS": "0",
            "Origin": "https://es.wallapop.com",
            "Referer": "https://es.wallapop.com/",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        }

        response = await client.get(WALLAPOP_SEARCH_URL, params=params, headers=headers)
        response.raise_for_status()
        return self._parse_response(response.json())

    def _parse_response(self, data: dict) -> List[WallapopListing]:
        listings = []
        for item in data.get("search_objects", []):
            try:
                listing = self._parse_item(item)
                if listing:
                    listings.append(listing)
            except Exception as exc:
                logger.debug("Failed to parse Wallapop item: %s", exc)
        return listings

    def _parse_item(self, item: dict) -> Optional[WallapopListing]:
        title = item.get("title", "").strip()
        if not title:
            return None

        price_info = item.get("price", {})
        price = float(price_info.get("amount", 0))
        currency = price_info.get("currency", "EUR")

        location_info = item.get("location", {})
        location = location_info.get("city") or location_info.get("zip") or "Unknown"

        user_info = item.get("user", {})
        seller_name = user_info.get("micro_name") or user_info.get("username") or "Unknown"
        seller_kind = user_info.get("kind", "normal")
        seller_type = "professional" if seller_kind in ("professional", "pro") else "individual"

        score_info = user_info.get("score", {}) or {}
        seller_reviews = int(score_info.get("reviews_count", 0))
        seller_score = float(score_info.get("scoring", 0.0))

        web_slug = item.get("web_slug", "")
        url = f"{WALLAPOP_ITEM_BASE}/{web_slug}" if web_slug else "https://es.wallapop.com"

        description = (item.get("description") or "")[:300]
        raw_condition = item.get("condition") or ""
        condition = _CONDITION_LABELS.get(raw_condition, raw_condition or "used")

        return WallapopListing(
            title=title,
            price=price,
            currency=currency,
            location=location,
            seller_name=seller_name,
            seller_type=seller_type,
            seller_reviews=seller_reviews,
            seller_score=seller_score,
            url=url,
            description=description,
            condition=condition,
        )
