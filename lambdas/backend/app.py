from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

import pygeohash
from fastapi import FastAPI, HTTPException
from boto3.dynamodb.conditions import Key

from .db import get_taxon_summary_table, get_taxons_table

app = FastAPI(title="Wyldshift API")


@app.get("/")
def root():
    """Health check endpoint."""
    return {"status": "ok"}


def _isoformat(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def _parse_observed_on(value: str | None) -> datetime | None:
    if not value:
        return None
    value = value.replace("Z", "+00:00")
    try:
        if "T" in value:
            return datetime.fromisoformat(value)
        parsed_date = date.fromisoformat(value)
        return datetime.combine(parsed_date, datetime.min.time(), tzinfo=timezone.utc)
    except ValueError:
        return None


def _to_int(value: int | Decimal | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return int(value)
    return int(value)


def _compute_recency(min_date: datetime, max_date: datetime, value: datetime) -> float:
    if min_date == max_date:
        return 0.5
    total = (max_date - min_date).total_seconds()
    delta = (value - min_date).total_seconds()
    return max(0.0, min(1.0, delta / total))


@app.get("/taxons")
def list_taxons() -> list[dict[str, Any]]:
    table = get_taxons_table()
    items: list[dict[str, Any]] = []
    response = table.scan()
    items.extend(response.get("Items", []))
    while "LastEvaluatedKey" in response:
        response = table.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
        items.extend(response.get("Items", []))

    items.sort(key=lambda item: item.get("name", ""))
    return [
        {"taxon_id": _to_int(item.get("taxon_id")), "name": item.get("name")}
        for item in items
    ]


@app.get("/reduced_observations")
def get_reduced_observations(taxon_id: int) -> dict[str, Any]:
    taxons_table = get_taxons_table()
    taxon_response = taxons_table.get_item(Key={"taxon_id": taxon_id})
    taxon_item = taxon_response.get("Item")
    if not taxon_item:
        raise HTTPException(status_code=404, detail="taxon_id not found")

    summary_table = get_taxon_summary_table()
    items: list[dict[str, Any]] = []
    response = summary_table.query(
        KeyConditionExpression=Key("taxon_id").eq(taxon_id)
    )
    items.extend(response.get("Items", []))
    while "LastEvaluatedKey" in response:
        response = summary_table.query(
            KeyConditionExpression=Key("taxon_id").eq(taxon_id),
            ExclusiveStartKey=response["LastEvaluatedKey"],
        )
        items.extend(response.get("Items", []))

    if not items:
        return {
            "taxon_id": _to_int(taxon_item.get("taxon_id")),
            "name": taxon_item.get("name"),
            "first_observed_at": None,
            "last_observed_at": None,
            "reduced_observations": [],
        }

    parsed_first_dates = [
        _parse_observed_on(item.get("first_observed_at")) for item in items
    ]
    parsed_last_dates = [
        _parse_observed_on(item.get("last_observed_at")) for item in items
    ]
    min_date = min((d for d in parsed_first_dates if d is not None), default=None)
    max_date = max((d for d in parsed_last_dates if d is not None), default=None)

    if min_date is None or max_date is None:
        return {
            "taxon_id": _to_int(taxon_item.get("taxon_id")),
            "name": taxon_item.get("name"),
            "first_observed_at": None,
            "last_observed_at": None,
            "reduced_observations": [],
        }

    reduced_observations = []
    for item in items:
        geohash = item.get("geohash")
        if not geohash:
            continue
        lat, lon = pygeohash.decode(geohash)
        first_observed_at = _parse_observed_on(item.get("first_observed_at"))
        if first_observed_at is None:
            continue
        reduced_observations.append(
            {
                "coords": [lat, lon],
                "recency": _compute_recency(min_date, max_date, first_observed_at),
            }
        )

    return {
        "taxon_id": _to_int(taxon_item.get("taxon_id")),
        "name": taxon_item.get("name"),
        "first_observed_at": _isoformat(min_date),
        "last_observed_at": _isoformat(max_date),
        "reduced_observations": reduced_observations,
    }


# Lambda handler wrapper for AWS Lambda
try:
    from mangum import Mangum
    handler = Mangum(app)
except ImportError:
    # If running locally without mangum, handler is not needed
    handler = None
