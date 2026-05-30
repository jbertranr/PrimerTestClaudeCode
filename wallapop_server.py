#!/usr/bin/env python3
"""
Wallapop Web Interface — Flask backend

Run with:
  pip install flask
  python wallapop_server.py

Then open http://localhost:5001 in your browser.
"""

import asyncio
import json
import logging
import os
from dataclasses import asdict

from flask import Flask, jsonify, render_template, request

from scrapers.wallapop_scraper import WallapopScraper

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__)


@app.route("/")
def index():
    return render_template("wallapop.html")


@app.route("/api/search")
def search():
    query = request.args.get("query", "").strip()
    if not query:
        return jsonify({"error": "Missing 'query' parameter"}), 400

    try:
        min_price = float(request.args["min_price"]) if request.args.get("min_price") else None
        max_price = float(request.args["max_price"]) if request.args.get("max_price") else None
        max_results = int(request.args.get("max_results", 20))
        max_results = max(1, min(max_results, 100))
        latitude = float(request.args.get("lat", 40.4165))
        longitude = float(request.args.get("lon", -3.7026))
        country = request.args.get("country", "es")
        order_by = request.args.get("order_by", "newest")
    except ValueError as exc:
        return jsonify({"error": f"Invalid parameter: {exc}"}), 400

    scraper = WallapopScraper(
        query=query,
        min_price=min_price,
        max_price=max_price,
        max_results=max_results,
        latitude=latitude,
        longitude=longitude,
        country=country,
        order_by=order_by,
    )

    try:
        listings = asyncio.run(scraper.scrape())
    except Exception as exc:
        logger.error("Scraper error: %s", exc)
        return jsonify({"error": "Failed to fetch results from Wallapop"}), 502

    results = [
        {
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
        for l in listings
    ]

    return jsonify({"query": query, "count": len(results), "results": results})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="0.0.0.0", port=port, debug=False)
