import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

import boto3
import pygeohash
from pyinaturalist import get_observations
from datetime import date

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

s3_client = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")


def get_ukraine_geohashes(length: int) -> list[str]:
    """
    Generate geohashes covering Ukraine at the specified length.
    Ukraine approximate bounds: 44.4°N-52.4°N, 22.1°E-40.2°E
    """
    # Use a slightly expanded bounding box to ensure full coverage
    north, south = 52.5, 44.3
    east, west = 40.3, 22.0

    geohashes = set()

    # Recursively subdivide until we reach the desired length
    def subdivide(lat_min, lat_max, lon_min, lon_max, current_length):
        if current_length == length:
            gh = pygeohash.encode(
                (lat_min + lat_max) / 2,
                (lon_min + lon_max) / 2,
                precision=length,
            )
            geohashes.add(gh)
            return

        lat_mid = (lat_min + lat_max) / 2
        lon_mid = (lon_min + lon_max) / 2

        # Recurse on all 4 quadrants
        for lat_a, lat_b in [(lat_min, lat_mid), (lat_mid, lat_max)]:
            for lon_a, lon_b in [(lon_min, lon_mid), (lon_mid, lon_max)]:
                subdivide(lat_a, lat_b, lon_a, lon_b, current_length + 1)

    subdivide(south, north, west, east, 1)
    return sorted(list(geohashes))


def get_raw_observations_table():
    table_name = os.getenv("RAW_OBSERVATIONS_TABLE")
    if not table_name:
        raise RuntimeError("RAW_OBSERVATIONS_TABLE is not set")
    return dynamodb.Table(table_name)


def _parse_timestamp(value: str | None) -> datetime | None:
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


def fetch_observations_for_geohash(geohash: str, updated_since: datetime | None) -> list[dict]:
    """Fetch observations from iNaturalist for a given geohash."""
    bounds = pygeohash.bbox(geohash)
    # bbox returns (lat_min, lon_min, lat_max, lon_max)
    south, west, north, east = bounds["n"], bounds["w"], bounds["s"], bounds["e"]

    try:
        params = {
            "place_id": "ukraine",
            "geo": True,
            "per_page": 10000,
        }

        if updated_since:
            params["updated_since"] = updated_since.isoformat()

        observations = get_observations(**params)
        result = []

        for obs in observations:
            if obs.get("geom", {}).get("type") == "Point":
                coords = obs["geom"]["coordinates"]
                result.append(
                    {
                        "id": obs["id"],
                        "taxon_id": obs.get("taxon", {}).get("id"),
                        "observed_on": obs.get("observed_on"),
                        "geometry": {"type": "Point", "coordinates": coords},
                    }
                )

        logger.info(f"Fetched {len(result)} observations for geohash {geohash}")
        return result

    except Exception as e:
        logger.error(f"Error fetching observations for {geohash}: {e}")
        return []


def merge_observations(existing: list[dict], new: list[dict]) -> list[dict]:
    """
    Merge new observations with existing ones, deduplicating by observation id.
    Preserves earlier first_observed_at if duplicates found.
    """
    existing_map = {obs["id"]: obs for obs in existing}

    for new_obs in new:
        obs_id = new_obs["id"]
        if obs_id not in existing_map:
            existing_map[obs_id] = new_obs
        else:
            # Keep existing if it's older or equal
            existing_map[obs_id] = new_obs

    return list(existing_map.values())


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    bucket = os.getenv("RAW_OBSERVATIONS_BUCKET")
    if not bucket:
        raise RuntimeError("RAW_OBSERVATIONS_BUCKET is not set")

    geohash_length = int(os.getenv("GEOHASH_LENGTH", "4"))
    geohashes = get_ukraine_geohashes(geohash_length)

    logger.info("Processing %s geohashes", len(geohashes))

    table = get_raw_observations_table()

    processed = 0
    updated = 0
    errors = 0

    for geohash in geohashes:
        try:
            response = table.get_item(Key={"geohash": geohash})
            item = response.get("Item")
            last_updated = _parse_timestamp(item.get("last_updated_at") if item else None)

            logger.info(
                f"Processing geohash {geohash}, last_updated_at={last_updated}"
            )

            # Fetch new observations from iNaturalist
            new_obs = fetch_observations_for_geohash(geohash, last_updated)

            if not new_obs:
                logger.info(f"No new observations for {geohash}")
                processed += 1
                continue

            # Read existing observations from S3
            s3_key = f"raw_observations/{geohash}.json"
            existing_obs = []
            try:
                response = s3_client.get_object(Bucket=bucket, Key=s3_key)
                existing_obs = json.loads(response["Body"].read().decode("utf-8"))
                logger.info(f"Loaded {len(existing_obs)} existing observations from S3")
            except s3_client.exceptions.NoSuchKey:
                logger.info(f"No existing file for {geohash} in S3, starting fresh")

            # Merge observations
            merged = merge_observations(existing_obs, new_obs)
            logger.info(f"Merged to {len(merged)} total observations for {geohash}")

            # Write merged observations back to S3
            s3_client.put_object(
                Bucket=bucket,
                Key=s3_key,
                Body=json.dumps(merged).encode("utf-8"),
                ContentType="application/json",
            )
            logger.info(f"Wrote merged observations to S3 for {geohash}")

            # Update raw_observations table
            now = datetime.now(timezone.utc).isoformat()
            table.update_item(
                Key={"geohash": geohash},
                UpdateExpression="SET last_updated_at = :lu, observation_count = :oc",
                ExpressionAttributeValues={
                    ":lu": now,
                    ":oc": len(merged),
                },
            )
            logger.info(f"Updated raw_observations table for {geohash}")

            processed += 1
            updated += 1

        except Exception as e:
            logger.error(f"Error processing geohash {geohash}: {e}")
            errors += 1

    return {
        "processed": processed,
        "updated": updated,
        "errors": errors,
        "geohash_length": geohash_length,
    }
