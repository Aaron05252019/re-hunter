import json

import pytest
from helpers.rules import Listing
from helpers.state import PricesStore, RunsStore, SeenStore


def make_listing(**kwargs) -> Listing:
    defaults = dict(
        source="zillow", listing_id="abc123", address="123 Main St",
        price=350000, beds=3.0, baths=2.0, sqft=1200,
        zestimate=None, dom=None, price_cuts=None,
        url="https://zillow.com/homes/123", description="test",
    )
    defaults.update(kwargs)
    return Listing(**defaults)


def test_seen_store_contains_after_add(tmp_path):
    store = SeenStore(tmp_path / "seen.jsonl")
    assert not store.contains("zillow", "abc123")
    store.add("zillow", "abc123")
    assert store.contains("zillow", "abc123")


def test_seen_store_different_source_not_contained(tmp_path):
    store = SeenStore(tmp_path / "seen.jsonl")
    store.add("zillow", "abc123")
    assert not store.contains("redfin", "abc123")


def test_seen_store_unknown_id_not_contained(tmp_path):
    store = SeenStore(tmp_path / "seen.jsonl")
    store.add("zillow", "abc123")
    assert not store.contains("zillow", "xyz999")


def test_seen_store_persists_across_instances(tmp_path):
    path = tmp_path / "seen.jsonl"
    SeenStore(path).add("zillow", "abc123")
    assert SeenStore(path).contains("zillow", "abc123")


def test_prices_store_add_and_recent_for(tmp_path):
    store = PricesStore(tmp_path / "prices.jsonl")
    listing = make_listing(price=350000, sqft=1200)
    store.add("Austin TX", listing, typical_price=360000)
    recent = store.recent_for("Austin TX", days=90)
    assert len(recent) == 1
    assert recent[0]["price"] == 350000
    assert recent[0]["typical_price"] == 360000


def test_prices_store_wrong_profile_excluded(tmp_path):
    store = PricesStore(tmp_path / "prices.jsonl")
    store.add("Austin TX", make_listing(), typical_price=None)
    assert store.recent_for("Dallas TX", days=90) == []


def test_prices_store_persists_across_instances(tmp_path):
    path = tmp_path / "prices.jsonl"
    PricesStore(path).add("Austin TX", make_listing(price=300000), typical_price=None)
    recent = PricesStore(path).recent_for("Austin TX", days=90)
    assert len(recent) == 1
    assert recent[0]["price"] == 300000


def test_runs_store_record(tmp_path):
    path = tmp_path / "runs.jsonl"
    RunsStore(path).record(
        started_at="2026-05-25T07:00:00Z",
        finished_at="2026-05-25T07:01:30Z",
        source_status={"zillow": "ok", "redfin": "ok"},
        listing_counts={"raw": 10, "after_dedup": 8, "after_rules": 5, "scored": 5},
    )
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(records) == 1
    assert records[0]["source_status"] == {"zillow": "ok", "redfin": "ok"}
    assert records[0]["listing_counts"]["raw"] == 10
