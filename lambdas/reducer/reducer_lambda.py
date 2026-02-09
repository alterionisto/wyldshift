import json
import logging
import os
from datetime import date, datetime, timezone
from typing import Any

import boto3

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

s3_client = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")


def _get_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is not set")
    return value


def get_raw_observations_table():
    return dynamodb.Table(_get_env("RAW_OBSERVATIONS_TABLE"))


def get_reduced_observations_table():
    return dynamodb.Table(_get_env("REDUCED_OBSERVATIONS_TABLE"))


def get_taxon_summary_table():
    return dynamodb.Table(_get_env("TAXON_SUMMARY_TABLE"))


def get_taxons_table():
    return dynamodb.Table(_get_env("TAXONS_TABLE"))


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


def _normalize_observed_on(value: str) -> str:
    parsed = _parse_observed_on(value)
    if not parsed:
        return value
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()



def get_changed_geohashes_from_event(event: dict[str, Any]) -> list[str]:
    """
    Extract geohashes from S3 event records.
    S3 event format: Records[*].s3.object.key
    """
    geohashes = []
    for record in event.get("Records", []):
        key = record.get("s3", {}).get("object", {}).get("key", "")
        if key.startswith("raw_observations/") and key.endswith(".json"):
            geohash = key.replace("raw_observations/", "").replace(".json", "")
            if geohash:
                geohashes.append(geohash)
    return geohashes


def get_changed_geohashes_from_db(table: Any) -> list[str]:
    """
    Scan raw_observations for geohashes where last_updated_at > last_reduced_at.
    Falls back to all geohashes if this is the first run.
    """
    geohashes: list[str] = []
    response = table.scan()
    items = response.get("Items", [])
    while "LastEvaluatedKey" in response:
        response = table.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
        items.extend(response.get("Items", []))

    for item in items:
        geohash = item.get("geohash")
        if not geohash:
            continue
        last_updated = _parse_observed_on(item.get("last_updated_at"))
        last_reduced = _parse_observed_on(item.get("last_reduced_at"))
        if last_updated and (last_reduced is None or last_updated > last_reduced):
            geohashes.append(geohash)

    return sorted(set(geohashes))


def get_inat_taxon_info(taxon_id: int) -> str | None:
    """
    Attempt to fetch taxon name from iNaturalist API.
    Falls back to None if API fails or taxon not found.
    """
    try:
        from pyinaturalist import get_taxa
        taxa = get_taxa(taxon_id)
        if taxa and len(taxa) > 0:
            return taxa[0].get("name")
    except Exception as e:
        logger.warning(f"Could not fetch taxon {taxon_id} from iNaturalist: {e}")
    return None


def process_geohash(
    geohash: str,
    bucket: str,
    raw_table: Any,
    reduced_table: Any,
    summary_table: Any,
) -> tuple[int, set[int]]:
    """
    Process a single geohash:
    1. Read observations from S3
    2. Upsert into reduced_observations
    3. Collect taxon_ids
    4. Upsert into taxon_observation_summary with min/max dates
    5. Update raw_observations.last_reduced_at

    Returns: (observations_processed, taxon_ids_set)
    """
    taxon_ids = set()

    try:
        # Read observations from S3
        s3_key = f"raw_observations/{geohash}.json"
        try:
            response = s3_client.get_object(Bucket=bucket, Key=s3_key)
            observations = json.loads(response["Body"].read().decode("utf-8"))
            logger.info(f"Loaded {len(observations)} observations from S3 for {geohash}")
        except s3_client.exceptions.NoSuchKey:
            logger.warning(f"S3 file not found for {geohash}, skipping")
            return 0, set()

        # Upsert observations into reduced_observations and taxon summary tables
        for obs in observations:
            taxon_id = obs.get("taxon_id")
            observed_on = obs.get("observed_on")

            if not taxon_id or not observed_on:
                logger.warning(f"Skipping observation with missing taxon_id or observed_on: {obs}")
                continue

            taxon_ids.add(int(taxon_id))

            normalized_observed_on = _normalize_observed_on(str(observed_on))
            observed_dt = _parse_observed_on(normalized_observed_on)
            if observed_dt is None:
                logger.warning(f"Skipping observation with invalid observed_on: {observed_on}")
                continue

            reduced_key = {"geohash": geohash, "taxon_id": int(taxon_id)}
            reduced_item = reduced_table.get_item(Key=reduced_key).get("Item")
            reduced_first = _parse_observed_on(
                reduced_item.get("first_observed_at") if reduced_item else None
            )
            reduced_last = _parse_observed_on(
                reduced_item.get("last_observed_at") if reduced_item else None
            )

            new_first = observed_dt if reduced_first is None else min(reduced_first, observed_dt)
            new_last = observed_dt if reduced_last is None else max(reduced_last, observed_dt)
            reduced_table.put_item(
                Item={
                    **reduced_key,
                    "first_observed_at": new_first.astimezone(timezone.utc).isoformat(),
                    "last_observed_at": new_last.astimezone(timezone.utc).isoformat(),
                }
            )

            summary_key = {"taxon_id": int(taxon_id), "geohash": geohash}
            summary_item = summary_table.get_item(Key=summary_key).get("Item")
            summary_first = _parse_observed_on(
                summary_item.get("first_observed_at") if summary_item else None
            )
            summary_last = _parse_observed_on(
                summary_item.get("last_observed_at") if summary_item else None
            )

            new_summary_first = observed_dt if summary_first is None else min(summary_first, observed_dt)
            new_summary_last = observed_dt if summary_last is None else max(summary_last, observed_dt)
            summary_table.put_item(
                Item={
                    **summary_key,
                    "first_observed_at": new_summary_first.astimezone(timezone.utc).isoformat(),
                    "last_observed_at": new_summary_last.astimezone(timezone.utc).isoformat(),
                }
            )

        logger.info(f"Upserted {len(observations)} into reduced_observations for {geohash}")
        logger.info(f"Updated taxon_observation_summary for {len(taxon_ids)} taxons in {geohash}")

        # Update raw_observations.last_reduced_at
        now = datetime.now(timezone.utc).isoformat()
        raw_table.update_item(
            Key={"geohash": geohash},
            UpdateExpression="SET last_reduced_at = :lr",
            ExpressionAttributeValues={":lr": now},
        )

        logger.info(f"Finished processing geohash {geohash}")
        return len(observations), taxon_ids

    except Exception as e:
        logger.error(f"Error processing geohash {geohash}: {e}")
        raise


def insert_missing_taxons(taxons_table: Any, taxon_ids: set[int]) -> None:
    """
    For any new taxon_ids not already in taxons table, insert them.
    Attempt to fetch taxon name from iNaturalist.
    """
    if not taxon_ids:
        return

    existing_ids = set()
    for taxon_id in taxon_ids:
        response = taxons_table.get_item(Key={"taxon_id": int(taxon_id)})
        if response.get("Item"):
            existing_ids.add(int(taxon_id))

    missing_ids = taxon_ids - existing_ids
    if not missing_ids:
        return

    logger.info(f"Found {len(missing_ids)} missing taxon_ids, fetching names...")

    for taxon_id in missing_ids:
        name = get_inat_taxon_info(taxon_id)
        if not name:
            name = f"Unknown taxon {taxon_id}"

        taxons_table.put_item(
            Item={
                "taxon_id": int(taxon_id),
                "name": name,
            }
        )

    logger.info(f"Inserted {len(missing_ids)} new taxons")


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    bucket = os.getenv("RAW_OBSERVATIONS_BUCKET")
    if not bucket:
        raise RuntimeError("RAW_OBSERVATIONS_BUCKET is not set")

    logger.info("Reducer invoked with event: %s", event)

    raw_table = get_raw_observations_table()
    reduced_table = get_reduced_observations_table()
    summary_table = get_taxon_summary_table()
    taxons_table = get_taxons_table()

    # Determine changed geohashes: prefer S3 event, fall back to database scan
    geohashes_to_process = get_changed_geohashes_from_event(event)
    if not geohashes_to_process:
        logger.info("No S3 event geohashes found, scanning database for changes...")
        geohashes_to_process = get_changed_geohashes_from_db(raw_table)

    logger.info(f"Processing {len(geohashes_to_process)} changed geohashes")

    total_observations = 0
    all_taxon_ids = set()
    processed_geohashes = 0
    errors = 0

    try:
        for geohash in geohashes_to_process:
            try:
                obs_count, taxon_ids = process_geohash(
                    geohash,
                    bucket,
                    raw_table,
                    reduced_table,
                    summary_table,
                )
                total_observations += obs_count
                all_taxon_ids.update(taxon_ids)
                processed_geohashes += 1
            except Exception as e:
                logger.error(f"Failed to process geohash {geohash}: {e}")
                errors += 1

        # Insert any new taxons discovered during processing
        if all_taxon_ids:
            insert_missing_taxons(taxons_table, all_taxon_ids)

    return {
        "status": "ok",
        "processed_geohashes": processed_geohashes,
        "total_observations": total_observations,
        "unique_taxons": len(all_taxon_ids),
        "errors": errors,
    }
