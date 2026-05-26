from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


@dataclass
class SearchProfile:
    name: str
    location: str
    zipcodes: list[str]
    max_price: int
    min_beds: int
    min_baths: float
    min_sqft: int | None
    sources: list[str]
    notes: str
    profile_hash: str
    raw_block: str


def parse_watchlist(text: str) -> list[SearchProfile]:
    profiles = []
    blocks = re.split(r'^##\s+', text, flags=re.MULTILINE)[1:]
    for block in blocks:
        lines = block.strip().split('\n')
        name = lines[0].strip()
        if not name:
            raise ValueError("Profile has empty name (check your ## headings)")
        raw = '\n'.join(lines[1:])
        kv = _parse_kv(raw)
        _req(kv, 'type', name)
        profiles.append(SearchProfile(
            name=name,
            location=_req(kv, 'location', name),
            zipcodes=_parse_list(kv.get('zipcodes', '')),
            max_price=int(_req(kv, 'max_price', name)),
            min_beds=int(_req(kv, 'min_beds', name)),
            min_baths=float(_req(kv, 'min_baths', name)),
            min_sqft=int(kv['min_sqft']) if 'min_sqft' in kv else None,
            sources=_parse_list(_req(kv, 'sources', name)),
            notes=kv.get('notes', ''),
            profile_hash=hashlib.md5(block.encode()).hexdigest()[:8],
            raw_block=block,
        ))
    return profiles


def _parse_kv(text: str) -> dict[str, str]:
    kv: dict[str, str] = {}
    for line in text.split('\n'):
        m = re.match(r'^\s*-\s+(\w+):\s*(.*)', line)
        if m:
            kv[m.group(1)] = m.group(2).strip()
    return kv


def _req(kv: dict[str, str], key: str, name: str) -> str:
    if key not in kv:
        raise ValueError(f"Profile '{name}' missing required field: {key}")
    return kv[key]


def _parse_list(val: str) -> list[str]:
    return [v.strip() for v in val.split(',') if v.strip()]
