#!/usr/bin/env python3
"""
Wallapop Scraper CLI

Search Wallapop for second-hand listings and get structured results.

Usage:
  python wallapop_cli.py "bicicleta de montaña"
  python wallapop_cli.py "bici" --max-price 300 --max-results 50
  python wallapop_cli.py "iphone 13" --order price_low_to_high --output json
  python wallapop_cli.py "sofa" --lat 41.3851 --lon 2.1734 --save results.csv
"""

import argparse
import asyncio
import csv
import io
import json
import logging
import sys
from typing import List

from scrapers.wallapop_scraper import WallapopListing, WallapopScraper


def _print_table(listings: List[WallapopListing]) -> None:
    if not listings:
        print("No listings found.")
        return

    title_w = min(40, max((len(l.title) for l in listings), default=5))
    loc_w = min(18, max((len(l.location) for l in listings), default=8))
    seller_w = min(16, max((len(l.seller_name) for l in listings), default=6))

    header = (
        f"{'#':>3}  "
        f"{'Title':<{title_w}}  "
        f"{'Price':>12}  "
        f"{'Location':<{loc_w}}  "
        f"{'Seller':<{seller_w}}  "
        f"{'Type':<14}  "
        f"{'Reviews':>7}  "
        f"{'Score':>5}  "
        f"{'Condition':<12}"
    )
    sep = "─" * len(header)

    print(sep)
    print(header)
    print(sep)

    for i, l in enumerate(listings, 1):
        price_str = f"{l.price:.2f} {l.currency}"
        print(
            f"{i:>3}  "
            f"{l.title[:title_w]:<{title_w}}  "
            f"{price_str:>12}  "
            f"{l.location[:loc_w]:<{loc_w}}  "
            f"{l.seller_name[:seller_w]:<{seller_w}}  "
            f"{l.seller_type:<14}  "
            f"{l.seller_reviews:>7}  "
            f"{l.seller_score:>5.1f}  "
            f"{l.condition:<12}"
        )

    print(sep)
    print(f"\n{len(listings)} listing(s) found.")


def _to_dict(l: WallapopListing) -> dict:
    return {
        "title": l.title,
        "price": l.price,
        "currency": l.currency,
        "location": l.location,
        "seller_name": l.seller_name,
        "seller_type": l.seller_type,
        "seller_reviews": l.seller_reviews,
        "seller_score": l.seller_score,
        "condition": l.condition,
        "url": l.url,
        "description": l.description,
    }


def _print_json(listings: List[WallapopListing]) -> None:
    print(json.dumps([_to_dict(l) for l in listings], ensure_ascii=False, indent=2))


def _print_csv(listings: List[WallapopListing]) -> None:
    fields = [
        "title", "price", "currency", "location",
        "seller_name", "seller_type", "seller_reviews", "seller_score",
        "condition", "url", "description",
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for l in listings:
        writer.writerow(_to_dict(l))
    print(buf.getvalue(), end="")


def _save_file(listings: List[WallapopListing], path: str) -> None:
    fields = [
        "title", "price", "currency", "location",
        "seller_name", "seller_type", "seller_reviews", "seller_score",
        "condition", "url", "description",
    ]
    if path.endswith(".json"):
        with open(path, "w", encoding="utf-8") as f:
            json.dump([_to_dict(l) for l in listings], f, ensure_ascii=False, indent=2)
    else:
        if not path.endswith(".csv"):
            path += ".csv"
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for l in listings:
                writer.writerow(_to_dict(l))
    print(f"Saved {len(listings)} listing(s) → {path}")


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="wallapop_cli.py",
        description="Search Wallapop for second-hand listings",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    parser.add_argument("query", help="What to search for (e.g. 'bicicleta', 'iphone 13')")

    filter_group = parser.add_argument_group("filters")
    filter_group.add_argument("--min-price", type=float, metavar="EUR", help="Minimum price in EUR")
    filter_group.add_argument("--max-price", type=float, metavar="EUR", help="Maximum price in EUR")
    filter_group.add_argument(
        "--order",
        choices=["newest", "price_low_to_high", "price_high_to_low", "closest"],
        default="newest",
        dest="order_by",
        metavar="ORDER",
        help="Sort order: newest (default), price_low_to_high, price_high_to_low, closest",
    )
    filter_group.add_argument(
        "--max-results", type=int, default=20, metavar="N",
        help="Maximum number of results to fetch (default: 20)",
    )

    location_group = parser.add_argument_group("location")
    location_group.add_argument(
        "--lat", type=float, default=40.4165, metavar="LAT",
        help="Latitude for distance sorting (default: Madrid 40.4165)",
    )
    location_group.add_argument(
        "--lon", type=float, default=-3.7026, metavar="LON",
        help="Longitude for distance sorting (default: Madrid -3.7026)",
    )
    location_group.add_argument(
        "--country", default="es", metavar="CODE",
        help="Country code (default: es)",
    )

    output_group = parser.add_argument_group("output")
    output_group.add_argument(
        "--output", choices=["table", "json", "csv"], default="table",
        help="Console output format (default: table)",
    )
    output_group.add_argument(
        "--save", metavar="FILE",
        help="Also save results to a file (.csv or .json)",
    )
    output_group.add_argument(
        "--verbose", "-v", action="store_true",
        help="Show debug logs",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    print(f"\nSearching Wallapop for: {args.query!r}", file=sys.stderr)
    if args.min_price or args.max_price:
        lo = f"{args.min_price:.0f}" if args.min_price else "0"
        hi = f"{args.max_price:.0f}" if args.max_price else "∞"
        print(f"Price range: {lo} – {hi} EUR", file=sys.stderr)
    print(f"Order: {args.order_by} | Max results: {args.max_results}\n", file=sys.stderr)

    scraper = WallapopScraper(
        query=args.query,
        min_price=args.min_price,
        max_price=args.max_price,
        max_results=args.max_results,
        latitude=args.lat,
        longitude=args.lon,
        country=args.country,
        order_by=args.order_by,
    )

    listings = asyncio.run(scraper.scrape())

    if args.output == "json":
        _print_json(listings)
    elif args.output == "csv":
        _print_csv(listings)
    else:
        _print_table(listings)

    if args.save:
        _save_file(listings, args.save)

    return 0


if __name__ == "__main__":
    sys.exit(main())
