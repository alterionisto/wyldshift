import json
import logging
import os
from datetime import datetime, timezone, date
from typing import Any
from functools import cache

import boto3
import pygeohash
from pyinaturalist import get_observations
from ukraine_geohashes import get_ukraine_geohashes

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

s3_client = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")

bucket = os.getenv("RAW_OBSERVATIONS_BUCKET")
if not bucket:
    raise RuntimeError("RAW_OBSERVATIONS_BUCKET is not set")
now = datetime.now(timezone.utc).isoformat()

@cache
def get_raw_observations_table():
    table_name = os.getenv("RAW_OBSERVATIONS_TABLE")
    if not table_name:
        raise RuntimeError("RAW_OBSERVATIONS_TABLE is not set")
    return dynamodb.Table(table_name)


def fetch_observations_for_geohash(geohash: str, updated_since: datetime | None) -> list[dict]:
    """Fetch observations from iNaturalist for a given geohash."""
    bounds = pygeohash.bbox(geohash)
    # bbox returns (lat_min, lon_min, lat_max, lon_max)
    south, west, north, east = bounds["n"], bounds["w"], bounds["s"], bounds["e"]

    try:
        params = {
            "place_id": "ukraine",
            "geo": True,
            "per_page": 200,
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
        raise


# def merge_observations(existing: list[dict], new: list[dict]) -> list[dict]:
#     """
#     Merge new observations with existing ones, deduplicating by observation id.
#     Preserves earlier first_observed_at if duplicates found.
#     """
#     existing_map = {obs["id"]: obs for obs in existing}

#     for new_obs in new:
#         obs_id = new_obs["id"]
#         if obs_id not in existing_map:
#             existing_map[obs_id] = new_obs
#         else:
#             # Keep existing if it's older or equal
#             existing_map[obs_id] = new_obs

#     return list(existing_map.values())

def update_raw_observations_entry(geohash: str, last_updated: str, observation_count: int | None) -> None:
    table = get_raw_observations_table()
    update_expression = "SET last_updated_at = :lu"
    expression_values = {":lu": last_updated}

    if observation_count is not None:
        update_expression += ", observation_count = :oc"
        expression_values[":oc"] = observation_count

    table.update_item(
        Key={"geohash": geohash},
        UpdateExpression=update_expression,
        ExpressionAttributeValues=expression_values,
    )
    logger.info(f"Updated raw_observations table for {geohash} with last_updated_at={last_updated} and observation_count={observation_count}")


def write_raw_observations_to_s3(geohash: str, observations: list[dict]) -> None:
    s3_key = f"{geohash}.json"
    s3_client.put_object(
        Bucket=bucket,
        Key=s3_key,
        Body=json.dumps(observations).encode("utf-8"),
        ContentType="application/json",
    )
    logger.info(f"Wrote observations to S3 for {geohash}")


def get_raw_observations_entry(geohash: str) -> dict | None:
    table = get_raw_observations_table()
    response = table.get_item(Key={"geohash": geohash})
    return response.get("Item")


def write_observations_to_s3(geohash: str, observations: list[dict]) -> None:
    s3_key = f"{geohash}.json"
    s3_client.put_object(
        Bucket=bucket,
        Key=s3_key,
        Body=json.dumps(observations).encode("utf-8"),
        ContentType="application/json",
    )
    logger.info(f"Wrote observations to S3 for {geohash}")


def handler(event, context: Any):
    geohash_length = int(os.getenv("GEOHASH_LENGTH", "4"))
    geohashes = get_ukraine_geohashes(geohash_length)

    logger.info("Processing %s geohashes", len(geohashes))

    for geohash in geohashes:
        item = get_raw_observations_entry(geohash)
        if item:
            logger.info(f"Found existing record for {geohash} in raw_observations table, skipping fetch")
            continue

        logger.info(f"Processing geohash {geohash}")

        new_obs = fetch_observations_for_geohash(geohash)
        if not new_obs:
            logger.info(f"No new observations for {geohash}")
            update_raw_observations_entry(geohash, now)  
            continue

        # existing_obs = []
        # try:
        #     # response = s3_client.get_object(Bucket=bucket, Key=s3_key)
        #     # existing_obs = json.loads(response["Body"].read().decode("utf-8"))
        #     logger.info(f"Loaded {len(existing_obs)} existing observations from S3")
        # except s3_client.exceptions.NoSuchKey:
        #     logger.info(f"No existing file for {geohash} in S3, starting fresh")

        # Merge observations
        # merged = merge_observations(existing_obs, new_obs)
        # logger.info(f"Merged to {len(merged)} total observations for {geohash}")

        write_raw_observations_to_s3(geohash, new_obs)
        update_raw_observations_entry(geohash, now, len(new_obs))

    return "OK"

