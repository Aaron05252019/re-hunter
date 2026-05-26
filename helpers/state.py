from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from helpers.rules import Listing


class SeenStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._seen: set[tuple[str, str]] = set()
        if path.exists():
            for line in path.read_text().splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self._seen.add((rec["source"], rec["listing_id"]))

    def contains(self, source: str, listing_id: str) -> bool:
        return (source, listing_id) in self._seen

    def add(self, source: str, listing_id: str) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a") as f:
            f.write(json.dumps({"source": source, "listing_id": listing_id}) + "\n")
        self._seen.add((source, listing_id))


class PricesStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._records: list[dict] = []
        if path.exists():
            for line in path.read_text().splitlines():
                if line.strip():
                    self._records.append(json.loads(line))

    def add(self, profile_name: str, listing: Listing, typical_price: int | None) -> None:
        rec = {
            "profile_name": profile_name,
            "listing_id": listing.listing_id,
            "source": listing.source,
            "price": listing.price,
            "sqft": listing.sqft,
            "typical_price": typical_price,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        self._records.append(rec)

    def recent_for(self, profile_name: str, days: int) -> list[dict]:
        cutoff = datetime.now(timezone.utc).timestamp() - days * 86400
        result = []
        for rec in self._records:
            if rec["profile_name"] != profile_name:
                continue
            try:
                ts = datetime.fromisoformat(rec["recorded_at"]).timestamp()
            except (KeyError, ValueError):
                continue
            if ts >= cutoff:
                result.append(rec)
        return result


class RunsStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def record(
        self,
        started_at: str,
        finished_at: str,
        source_status: dict[str, str],
        listing_counts: dict[str, int],
    ) -> None:
        rec = {
            "started_at": started_at,
            "finished_at": finished_at,
            "source_status": source_status,
            "listing_counts": listing_counts,
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a") as f:
            f.write(json.dumps(rec) + "\n")
