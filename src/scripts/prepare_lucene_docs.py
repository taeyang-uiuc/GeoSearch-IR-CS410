"""
Reads restaurant_reviews.csv and writes a .jsonl file for Pyserini/Lucene indexing.
Each line is one JSON doc with `contents` (BM25-indexed) and stored fields.

Usage:
    python src/scripts/prepare_lucene_docs.py \
        --input src/resources \
        --output src/resources/lucene_docs
"""

import argparse
import ast
import json
import os
from pathlib import Path
import sys
import pandas as pd

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from src.text_cleaning import clean_review_text, decode_byte_literal, format_address


PRICE_MAP = {"1": "low", "2": "medium", "3": "high", "4": "very high"}
POSITIVE_AMENITY_PHRASES = (
    ("OutdoorSeating", "outdoor seating."),
    ("RestaurantsGoodForGroups", "good for groups."),
    ("GoodForKids", "good for kids."),
    ("RestaurantsTakeOut", "takeout."),
    ("RestaurantsReservations", "reservations."),
    ("RestaurantsDelivery", "delivery."),
)


def parse_attributes(raw):
    try:
        parsed = ast.literal_eval(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def extract_attr(attrs, key, default=None):
    val = attrs.get(key, default)
    if val is None:
        return default
    if isinstance(val, str):
        val = val.strip().strip("'\"")
    return val


def parse_bool_attr(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        lowered = val.strip().lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
    return None


def build_contents(row, attrs):
    price = PRICE_MAP.get(str(extract_attr(attrs, "RestaurantsPriceRange2", "")).strip(), "unknown")
    noise = extract_attr(attrs, "NoiseLevel", "unknown")

    ambience_raw = extract_attr(attrs, "Ambience", {})
    if isinstance(ambience_raw, str):
        try:
            ambience_raw = ast.literal_eval(ambience_raw)
        except Exception:
            ambience_raw = {}
    ambience_tags = [k for k, v in ambience_raw.items() if str(v).strip().lower() == "true"] if isinstance(ambience_raw, dict) else []
    ambience_str = ", ".join(ambience_tags) if ambience_tags else "casual"

    parking_raw = extract_attr(attrs, "BusinessParking", {})
    if isinstance(parking_raw, str):
        try:
            parking_raw = ast.literal_eval(parking_raw)
        except Exception:
            parking_raw = {}
    has_valet = parse_bool_attr(parking_raw.get("valet") if isinstance(parking_raw, dict) else None) is True

    name = decode_byte_literal(row.get("name", "")).strip()
    city = decode_byte_literal(row["city"])
    review = clean_review_text(row["review"])

    parts = []
    if name:
        parts.append(f"{name}.")
    parts.extend([
        f"{row['label']} restaurant in {city}.",
        f"price: {price}.",
        f"noise: {noise}.",
    ])
    for key, phrase in POSITIVE_AMENITY_PHRASES:
        if parse_bool_attr(extract_attr(attrs, key)) is True:
            parts.append(phrase)
    if has_valet:
        parts.append("valet parking.")
    parts.extend([
        f"ambience: {ambience_str}.",
        f"stars: {row['stars']}.",
        f"reviews: {review}",
    ])
    return " ".join(parts)


def prepare(input_dir, output_dir):
    csv_path = os.path.join(input_dir, "restaurant_reviews.csv")
    df = pd.read_csv(csv_path)

    # drop rows missing coordinates or business_id
    df = df.dropna(subset=["latitude", "longitude", "business_id"])
    df = df[df["latitude"] != 0]

    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, "restaurants.jsonl")

    written = 0
    with open(out_path, "w", encoding="utf-8") as f:
        for _, row in df.iterrows():
            attrs = parse_attributes(row.get("attributes", "{}"))
            doc = {
                "id": row["business_id"],
                "contents": build_contents(row, attrs),
                "name": decode_byte_literal(row["name"]),
                "address": format_address(row["address"], row["city"], row["state"]),
                "lat": row["latitude"],
                "lon": row["longitude"],
            }
            f.write(json.dumps(doc, ensure_ascii=False) + "\n")
            written += 1

    print(f"Written {written} docs to {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="Directory containing restaurant_reviews.csv")
    parser.add_argument("--output", required=True, help="Output directory for .jsonl file")
    args = parser.parse_args()
    prepare(args.input, args.output)
