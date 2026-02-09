from functools import lru_cache
import os

import boto3


def _get_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is not set")
    return value


@lru_cache
def get_dynamodb_resource():
    return boto3.resource("dynamodb")


def get_table(env_var: str):
    return get_dynamodb_resource().Table(_get_env(env_var))


def get_taxons_table():
    return get_table("TAXONS_TABLE")


def get_taxon_summary_table():
    return get_table("TAXON_SUMMARY_TABLE")
