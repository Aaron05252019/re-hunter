# re-hunter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Claude-skill-driven pipeline that monitors residential real estate listings across Zillow, Redfin, Realtor.com, and Craigslist, scores them for deal quality, and emails a tiered summary via `/re-hunt`.

**Architecture:** Pure web-search pipeline (no browser automation or paid APIs) mirroring deal-hunter. Claude acts as both runner and LLM judge. State is tracked in JSONL files. All helpers are stdlib-only Python.

**Tech Stack:** Python 3.11+, pytest, smtplib (stdlib), tomllib (stdlib, 3.11+), dataclasses, pathlib

---

## File Map

| File | Role |
|------|------|
| `pyproject.toml` | Project metadata and dev dependencies |
| `.gitignore` | Ignore venv, state/, secrets/ |
| `watchlist.md` | User-edited search profiles |
| `config.toml` | Email settings, source flags, schedule hours, judge threshold |
| `helpers/__init__.py` | Empty package marker |
| `helpers/watchlist.py` | `SearchProfile` dataclass + `parse_watchlist()` |
| `helpers/rules.py` | `Listing` dataclass + `apply_rules()` |
| `helpers/state.py` | `SeenStore`, `PricesStore`, `RunsStore` (JSONL-backed) |
| `helpers/email_render.py` | `ScoredListing` dataclass + `render_email()` |
| `helpers/send_email.py` | `EmailConfig` dataclass + `send_email()` |
| `skill/SKILL.md` | Pipeline instructions for Claude (the `re-hunter` skill) |
| `~/.claude/commands/re-hunt.md` | Slash command that invokes the skill |
| `tests/test_watchlist.py` | Watchlist parser tests |
| `tests/test_rules.py` | Rules filter tests |
| `tests/test_state.py` | State store tests |

---

## Task 1: Project Scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `.gitignore`
- Create: `watchlist.md`
- Create: `config.toml`
- Create: `helpers/__init__.py`
- Create: `skill/` directory
- Create: `tests/` directory

- [ ] **Step 1: Create `pyproject.toml`**

Working directory for all steps in this plan: `/home/aaron/Desktop/repos/re-hunter`

```toml
[build-system]
requires = ["setuptools"]
build-backend = "setuptools.backends.legacy:build"

[project]
name = "re-hunter"
version = "0.1.0"
requires-python = ">=3.11"

[project.optional-dependencies]
dev = ["pytest"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 2: Create `.gitignore`**

```
.venv/
state/
secrets/
__pycache__/
*.pyc
*.egg-info/
.pytest_cache/
```

- [ ] **Step 3: Create `watchlist.md`**

```markdown
# Watchlist

One block per search profile. Required keys: type, location, max_price, min_beds, min_baths, sources.
Optional keys: zipcodes, min_sqft, notes.

## Austin TX starter home
- type: buy
- location: Austin, TX
- zipcodes: 78701, 78702, 78703
- max_price: 420000
- min_beds: 3
- min_baths: 2
- min_sqft: 1200
- sources: zillow, redfin, realtor, craigslist
- notes: prefer established neighborhoods, avoid flood zone, willing to do light cosmetic work
```

- [ ] **Step 4: Create `config.toml`**

```toml
[email]
to = "arkhorikami@yahoo.com"
from = "arkhorikami@yahoo.com"
smtp_host = "smtp.mail.yahoo.com"
smtp_port = 587
password_file = "secrets/smtp_password.txt"

[schedule]
morning_hour = 7
evening_hour = 19

[sources]
zillow_enabled = true
redfin_enabled = true
realtor_enabled = true
craigslist_enabled = true

[llm]
worth_a_look_min_score = 4
```

- [ ] **Step 5: Create empty package marker and directories**

```bash
mkdir -p helpers skill tests state secrets
touch helpers/__init__.py
```

- [ ] **Step 6: Create venv and install dev dependencies**

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

Expected: `Successfully installed re-hunter-0.1.0`

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml .gitignore watchlist.md config.toml helpers/__init__.py
git commit -m "chore: scaffold re-hunter project"
```

---

## Task 2: Watchlist Parser

**Files:**
- Create: `helpers/watchlist.py`
- Create: `tests/test_watchlist.py`

- [ ] **Step 1: Write the failing tests**

`tests/test_watchlist.py`:
```python
import pytest
from helpers.watchlist import parse_watchlist

VALID_WATCHLIST = """
## Austin TX starter home
- type: buy
- location: Austin, TX
- zipcodes: 78701, 78702
- max_price: 420000
- min_beds: 3
- min_baths: 2
- min_sqft: 1200
- sources: zillow, redfin
- notes: prefer established neighborhoods
"""

MINIMAL_WATCHLIST = """
## Minimal Profile
- type: buy
- location: Dallas, TX
- max_price: 300000
- min_beds: 2
- min_baths: 1
- sources: zillow
"""


def test_parse_valid_profile():
    profiles = parse_watchlist(VALID_WATCHLIST)
    assert len(profiles) == 1
    p = profiles[0]
    assert p.name == "Austin TX starter home"
    assert p.location == "Austin, TX"
    assert p.zipcodes == ["78701", "78702"]
    assert p.max_price == 420000
    assert p.min_beds == 3
    assert p.min_baths == 2.0
    assert p.min_sqft == 1200
    assert p.sources == ["zillow", "redfin"]
    assert p.notes == "prefer established neighborhoods"
    assert len(p.profile_hash) == 8


def test_missing_required_field_raises():
    bad = "## Test\n- type: buy\n- location: Austin, TX\n- min_beds: 3\n- min_baths: 2\n- sources: zillow\n"
    with pytest.raises(ValueError, match="max_price"):
        parse_watchlist(bad)


def test_optional_fields_absent():
    profiles = parse_watchlist(MINIMAL_WATCHLIST)
    p = profiles[0]
    assert p.zipcodes == []
    assert p.min_sqft is None
    assert p.notes == ""


def test_multiple_profiles():
    text = VALID_WATCHLIST + MINIMAL_WATCHLIST
    profiles = parse_watchlist(text)
    assert len(profiles) == 2
    assert profiles[0].name == "Austin TX starter home"
    assert profiles[1].name == "Minimal Profile"


def test_profile_hash_is_stable():
    profiles1 = parse_watchlist(VALID_WATCHLIST)
    profiles2 = parse_watchlist(VALID_WATCHLIST)
    assert profiles1[0].profile_hash == profiles2[0].profile_hash
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/bin/pytest tests/test_watchlist.py -v
```

Expected: `ModuleNotFoundError: No module named 'helpers.watchlist'`

- [ ] **Step 3: Implement `helpers/watchlist.py`**

```python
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
        raw = '\n'.join(lines[1:])
        kv = _parse_kv(raw)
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
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
.venv/bin/pytest tests/test_watchlist.py -v
```

Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add helpers/watchlist.py tests/test_watchlist.py
git commit -m "feat: add watchlist parser with SearchProfile dataclass"
```

---

## Task 3: Listing Model and Rules Filter

**Files:**
- Create: `helpers/rules.py`
- Create: `tests/test_rules.py`

- [ ] **Step 1: Write the failing tests**

`tests/test_rules.py`:
```python
from helpers.rules import Listing, apply_rules
from helpers.watchlist import SearchProfile


def make_profile(**kwargs) -> SearchProfile:
    defaults = dict(
        name="Test", location="Austin, TX", zipcodes=[],
        max_price=400000, min_beds=3, min_baths=2.0, min_sqft=1000,
        sources=["zillow"], notes="", profile_hash="abc123ab", raw_block="",
    )
    defaults.update(kwargs)
    return SearchProfile(**defaults)


def make_listing(**kwargs) -> Listing:
    defaults = dict(
        source="zillow", listing_id="abc123", address="123 Main St",
        price=350000, beds=3.0, baths=2.0, sqft=1200,
        zestimate=None, dom=None, price_cuts=None,
        url="https://zillow.com/homes/123", description="3 bed 2 bath house",
    )
    defaults.update(kwargs)
    return Listing(**defaults)


def test_passing_listing_survives():
    assert apply_rules(make_profile(), [make_listing()]) == [make_listing()]


def test_over_max_price_filtered():
    assert apply_rules(make_profile(max_price=400000), [make_listing(price=450000)]) == []


def test_at_max_price_survives():
    assert apply_rules(make_profile(max_price=400000), [make_listing(price=400000)]) == [make_listing(price=400000)]


def test_under_min_beds_filtered():
    assert apply_rules(make_profile(min_beds=3), [make_listing(beds=2.0)]) == []


def test_under_min_baths_filtered():
    assert apply_rules(make_profile(min_baths=2.0), [make_listing(baths=1.0)]) == []


def test_under_min_sqft_filtered():
    assert apply_rules(make_profile(min_sqft=1200), [make_listing(sqft=900)]) == []


def test_none_price_passes_through():
    listing = make_listing(price=None)
    assert apply_rules(make_profile(max_price=400000), [listing]) == [listing]


def test_none_beds_passes_through():
    listing = make_listing(beds=None)
    assert apply_rules(make_profile(min_beds=3), [listing]) == [listing]


def test_none_baths_passes_through():
    listing = make_listing(baths=None)
    assert apply_rules(make_profile(min_baths=2.0), [listing]) == [listing]


def test_none_sqft_passes_through():
    listing = make_listing(sqft=None)
    assert apply_rules(make_profile(min_sqft=1200), [listing]) == [listing]


def test_no_min_sqft_set_sqft_not_filtered():
    listing = make_listing(sqft=500)
    assert apply_rules(make_profile(min_sqft=None), [listing]) == [listing]
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/bin/pytest tests/test_rules.py -v
```

Expected: `ModuleNotFoundError: No module named 'helpers.rules'`

- [ ] **Step 3: Implement `helpers/rules.py`**

```python
from __future__ import annotations

from dataclasses import dataclass

from helpers.watchlist import SearchProfile


@dataclass
class Listing:
    source: str
    listing_id: str
    address: str | None
    price: int | None
    beds: float | None
    baths: float | None
    sqft: int | None
    zestimate: int | None
    dom: int | None
    price_cuts: int | None
    url: str
    description: str


def apply_rules(profile: SearchProfile, listings: list[Listing]) -> list[Listing]:
    survivors = []
    for listing in listings:
        if listing.price is not None and listing.price > profile.max_price:
            continue
        if listing.beds is not None and listing.beds < profile.min_beds:
            continue
        if listing.baths is not None and listing.baths < profile.min_baths:
            continue
        if (
            profile.min_sqft is not None
            and listing.sqft is not None
            and listing.sqft < profile.min_sqft
        ):
            continue
        survivors.append(listing)
    return survivors
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
.venv/bin/pytest tests/test_rules.py -v
```

Expected: `11 passed`

- [ ] **Step 5: Commit**

```bash
git add helpers/rules.py tests/test_rules.py
git commit -m "feat: add Listing model and rules filter"
```

---

## Task 4: State Stores

**Files:**
- Create: `helpers/state.py`
- Create: `tests/test_state.py`

- [ ] **Step 1: Write the failing tests**

`tests/test_state.py`:
```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/bin/pytest tests/test_state.py -v
```

Expected: `ModuleNotFoundError: No module named 'helpers.state'`

- [ ] **Step 3: Implement `helpers/state.py`**

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
.venv/bin/pytest tests/test_state.py -v
```

Expected: `9 passed`

- [ ] **Step 5: Run the full test suite to catch regressions**

```bash
.venv/bin/pytest -v
```

Expected: all tests pass (watchlist + rules + state)

- [ ] **Step 6: Commit**

```bash
git add helpers/state.py tests/test_state.py
git commit -m "feat: add SeenStore, PricesStore, RunsStore"
```

---

## Task 5: Email Renderer

**Files:**
- Create: `helpers/email_render.py`

No automated tests (rendering is verified manually via `--dry-run`).

- [ ] **Step 1: Implement `helpers/email_render.py`**

```python
from __future__ import annotations

from dataclasses import dataclass

from helpers.rules import Listing


@dataclass
class ScoredListing:
    profile_name: str
    listing: Listing
    score: int
    rationale: str
    typical_price: int | None


def render_email(
    scored: list[ScoredListing],
    worth_a_look_min_score: int,
    source_status: dict[str, str],
    run_seconds: float,
) -> tuple[str, str]:
    act_now = [s for s in scored if s.score == 5]
    worth_a_look = [s for s in scored if s.score == worth_a_look_min_score]
    on_radar = [s for s in scored if s.score == 3]

    subject = (
        f"re-hunter — {len(act_now)} act now, "
        f"{len(worth_a_look)} worth a look "
        f"({len(scored)} scored)"
    )

    lines: list[str] = []

    if act_now:
        lines.append("=== ACT NOW ===")
        for s in act_now:
            lines.extend(_format_listing(s))
        lines.append("")

    if worth_a_look:
        lines.append("=== WORTH A LOOK ===")
        for s in worth_a_look:
            lines.extend(_format_listing(s))
        lines.append("")

    if on_radar:
        lines.append("=== ON THE RADAR ===")
        for s in on_radar:
            lines.extend(_format_listing(s))
        lines.append("")

    if not (act_now or worth_a_look or on_radar):
        lines.append("Nothing notable this run.")
        lines.append("")

    lines.append("--- Sources ---")
    for src, status in source_status.items():
        lines.append(f"  {src}: {status}")
    lines.append(f"Run time: {run_seconds:.1f}s")

    return subject, "\n".join(lines)


def _format_listing(s: ScoredListing) -> list[str]:
    listing = s.listing
    header_parts = []
    if listing.address:
        header_parts.append(listing.address)
    if listing.price is not None:
        header_parts.append(f"${listing.price:,}")
    spec_parts = []
    if listing.beds is not None:
        spec_parts.append(f"{listing.beds:.0f}bd")
    if listing.baths is not None:
        spec_parts.append(f"{listing.baths:.1f}ba")
    if listing.sqft is not None:
        spec_parts.append(f"{listing.sqft:,}sqft")
    if spec_parts:
        header_parts.append(" / ".join(spec_parts))

    result = [
        f"[{s.profile_name}] {' | '.join(header_parts) or listing.url}",
        f"  Score: {s.score}/5 — {s.rationale}",
        f"  {listing.url}",
    ]
    if s.typical_price is not None:
        result.append(f"  Typical: ${s.typical_price:,}")
    return result
```

- [ ] **Step 2: Run the full test suite to confirm nothing broke**

```bash
.venv/bin/pytest -v
```

Expected: all tests pass

- [ ] **Step 3: Commit**

```bash
git add helpers/email_render.py
git commit -m "feat: add ScoredListing and email renderer"
```

---

## Task 6: Email Sender

**Files:**
- Create: `helpers/send_email.py`

No automated tests (SMTP is verified via `--dry-run` which skips send).

- [ ] **Step 1: Implement `helpers/send_email.py`**

```python
from __future__ import annotations

import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path


@dataclass
class EmailConfig:
    to: str
    from_addr: str
    smtp_host: str
    smtp_port: int
    password_file: Path


def send_email(cfg: EmailConfig, subject: str, body: str, unsent_dir: Path) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.from_addr
    msg["To"] = cfg.to
    msg.set_content(body)

    try:
        password = cfg.password_file.read_text().strip()
        context = ssl.create_default_context()
        with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port) as smtp:
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.login(cfg.from_addr, password)
            smtp.send_message(msg)
    except Exception as exc:
        unsent_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        (unsent_dir / f"{ts}.txt").write_text(f"Subject: {subject}\n\n{body}")
        raise RuntimeError(
            f"Email send failed (saved to {unsent_dir}): {exc}"
        ) from exc
```

- [ ] **Step 2: Run the full test suite**

```bash
.venv/bin/pytest -v
```

Expected: all tests pass

- [ ] **Step 3: Commit**

```bash
git add helpers/send_email.py
git commit -m "feat: add SMTP email sender with unsent/ fallback"
```

---

## Task 7: Skill Document

**Files:**
- Create: `skill/SKILL.md`

- [ ] **Step 1: Create `skill/SKILL.md`**

```markdown
---
name: re-hunter
description: Use when invoked by /re-hunt or by the scheduled morning/evening run. Reads watchlist.md, queries enabled sources for each profile, judges candidates 1-5 on price vs. market, motivated-seller signals, and rental yield, then emails a tiered summary.
---

# re-hunter

You are running a real estate deal-hunting pipeline. Follow these steps exactly.
The repo root for all paths below is `/home/aaron/Desktop/repos/re-hunter`.

## Arguments

The skill accepts an optional `--dry-run` flag. If present:
- Do not append to any state file.
- Do not send email.
- Print the rendered subject and body to stdout instead.

## Pipeline

### Step 1 — Load inputs

Read these files (use the Read tool):
- `watchlist.md`
- `config.toml`

Parse the watchlist by running:
```bash
.venv/bin/python -c "
from helpers.watchlist import parse_watchlist
import json
text = open('watchlist.md').read()
profiles = parse_watchlist(text)
print(json.dumps([{
    'name': p.name, 'location': p.location, 'zipcodes': p.zipcodes,
    'max_price': p.max_price, 'min_beds': p.min_beds, 'min_baths': p.min_baths,
    'min_sqft': p.min_sqft, 'sources': p.sources, 'notes': p.notes,
    'profile_hash': p.profile_hash, 'raw_block': p.raw_block,
} for p in profiles], indent=2))
"
```

Parse config.toml yourself (it is small and readable). Extract:
- `config.sources.*_enabled` — which sources are active
- `config.llm.worth_a_look_min_score`
- `config.email.*` — needed for Step 7

If `parse_watchlist` raises, stop and send an error email with subject
`re-hunter — watchlist parse error` and the exception text as the body.

### Step 2 — Query sources

Record `started_at = datetime.now(timezone.utc).isoformat()`.

Initialize `source_status: dict[str, str] = {}` and a flat list `all_listings: list[dict] = []`.

For each profile, for each source listed in `profile.sources` where `config.sources.<source>_enabled` is true:

**Build query strings.** If `profile.zipcodes` is non-empty, loop over each zip and build queries
substituting the zip for `<loc>`; otherwise use `profile.location` as `<loc>`.

Query templates (replace placeholders):
- General: `site:<domain> "<loc>" house <min_beds> bedroom <min_baths> bathroom under <max_price>`
- Price drop: `site:<domain> "<loc>" house "price reduced" under <max_price>`
- DOM: `site:<domain> "<loc>" house "days on market" <min_beds> bedroom under <max_price>`

Source domains:
- `zillow` → `zillow.com`
- `redfin` → `redfin.com`
- `realtor` → `realtor.com`
- `craigslist` → `craigslist.org`

For each query, call `WebSearch` tool and take the top 10 results.

**Parse each result into a Listing dict:**
- `source`: source name string
- `listing_id`: first 16 chars of MD5 hex of the result URL
- `address`: extract street address pattern (`NNN Word St`) from title or snippet; null if not found
- `price`: parse first `$NNN,NNN` or `$NNNk` or `$N.NM` pattern from title+snippet (convert to int);
  null if not found — **drop results where price is null**
- `beds`: parse `N bed` or `N bd` (int cast); null if not found
- `baths`: parse `N.N bath` or `N ba` (float cast); null if not found
- `sqft`: parse `N,NNN sq ft` or `NNNNsqft` (int cast); null if not found
- `zestimate`: for zillow results, look for `Zestimate: $NNN,NNN`; null otherwise
- `dom`: parse `(\d+) days on market` or `listed (\d+) days ago`; null if not found
- `price_cuts`: parse `(\d+) price cut` or set to 1 if "reduced" or "price cut" appears; null if not found
- `url`: result URL
- `description`: full snippet text
- `profile_name`: profile.name (for routing after dedup)

Wrap each source in try/except. On error, record `source_status[source] = f"error: {e}"` and continue.
On success, record `source_status[source] = "ok"`.

Append all parsed (non-null-price) listings to `all_listings`.

### Step 3 — Dedup

Run:
```bash
.venv/bin/python -c "
from helpers.state import SeenStore
from pathlib import Path
import json, sys
listings = json.load(sys.stdin)
s = SeenStore(Path('state/seen.jsonl'))
fresh = [l for l in listings if not s.contains(l['source'], l['listing_id'])]
print(json.dumps(fresh))
"
```

Pipe `all_listings` as JSON to stdin. Capture `fresh_listings`.

Record `listing_counts = {'raw': len(all_listings), 'after_dedup': len(fresh_listings)}`.

### Step 4 — Rules filter

Group `fresh_listings` by `profile_name`. For each group:

```bash
.venv/bin/python -c "
import json, sys
from helpers.watchlist import parse_watchlist
from helpers.rules import apply_rules, Listing
profile_dict, listings_raw = json.load(sys.stdin)
profiles = parse_watchlist(open('watchlist.md').read())
profile = next(p for p in profiles if p.name == profile_dict['name'])
listings = [Listing(**l) for l in listings_raw]
survivors = apply_rules(profile, listings)
print(json.dumps([l.__dict__ for l in survivors]))
"
```

Pipe `[profile_dict, listings_for_profile]` as JSON. Collect all survivors into `filtered_listings`.

Record `listing_counts['after_rules'] = len(filtered_listings)`.

### Step 5 — LLM judge (you, Claude, do this)

For each profile, look up recent comparables:
```bash
.venv/bin/python -c "
from helpers.state import PricesStore
from pathlib import Path
import json
s = PricesStore(Path('state/prices.jsonl'))
print(json.dumps(s.recent_for(profile_name='<profile_name>', days=90)))
"
```

For each listing in `filtered_listings`, score it 1–5 using this rubric (verbatim):

- **5** — Significantly below Zestimate/market AND strong rental yield (≥6% gross) AND
  motivated-seller signals (DOM >30 or price cuts). Notify immediately.
- **4** — Below market OR good rental yield with a reasonable price. Worth a serious look.
- **3** — Fairly priced, meets criteria. Only interesting if actively shopping.
- **2** — Marginal fit OR at/above market with no compelling angle.
- **1** — Over budget, missing key criteria, or junk that slipped past rules.

**Rental yield heuristic:** Estimate market monthly rent for `(location, beds)` using your knowledge
plus any snippet data. Compute `(estimated_monthly_rent × 12) / price`. Gross yield ≥ 6% is "strong."

**Motivated-seller signals:** DOM >30 days OR any mention of price reduction in snippet → positive signal.

**`typical_price`:** Median price from `recent_for` results if ≥3 comparables exist; else null.

Output one JSON object per listing:
```json
{
  "score": 4,
  "rationale": "Listed at $389k vs. Zestimate of $415k (-6%). 3/2 in 78702. Estimated rent $2,200/mo → 6.8% gross yield. No price cuts listed; DOM unknown.",
  "typical_price": 405000
}
```

Collect all results as `scored_records`:
```json
[
  {
    "profile_name": "Austin TX starter home",
    "listing": { ...listing dict... },
    "score": 4,
    "rationale": "...",
    "typical_price": 405000
  }
]
```

Record `listing_counts['scored'] = len(scored_records)`.

### Step 6 — Persist

Skip this step if `--dry-run`.

```bash
.venv/bin/python -c "
from helpers.state import SeenStore, PricesStore
from helpers.rules import Listing
from pathlib import Path
import json, sys
records = json.load(sys.stdin)
seen = SeenStore(Path('state/seen.jsonl'))
prices = PricesStore(Path('state/prices.jsonl'))
for rec in records:
    listing = Listing(**rec['listing'])
    seen.add(listing.source, listing.listing_id)
    prices.add(rec['profile_name'], listing, rec.get('typical_price'))
"
```

Pipe `scored_records` as JSON to stdin.

### Step 7 — Render and send

```bash
.venv/bin/python -c "
import json, sys
from helpers.email_render import render_email, ScoredListing
from helpers.rules import Listing
payload = json.load(sys.stdin)
scored = [ScoredListing(
    profile_name=s['profile_name'],
    listing=Listing(**s['listing']),
    score=s['score'],
    rationale=s['rationale'],
    typical_price=s.get('typical_price'),
) for s in payload['scored']]
subject, body = render_email(
    scored,
    worth_a_look_min_score=payload['worth_a_look_min_score'],
    source_status=payload['source_status'],
    run_seconds=payload['run_seconds'],
)
print(json.dumps({'subject': subject, 'body': body}))
"
```

Pipe this payload as JSON:
```json
{
  "scored": [ ...scored_records... ],
  "worth_a_look_min_score": 4,
  "source_status": { "zillow": "ok", ... },
  "run_seconds": 42.3
}
```

If `--dry-run`: print the returned subject and body to stdout. Done — skip Step 8.

Otherwise send:
```bash
.venv/bin/python -c "
import tomllib, json, sys
from pathlib import Path
from helpers.send_email import send_email, EmailConfig
cfg_raw = tomllib.loads(open('config.toml').read())['email']
cfg = EmailConfig(
    to=cfg_raw['to'],
    from_addr=cfg_raw['from'],
    smtp_host=cfg_raw['smtp_host'],
    smtp_port=cfg_raw['smtp_port'],
    password_file=Path(cfg_raw['password_file']),
)
data = json.load(sys.stdin)
send_email(cfg, subject=data['subject'], body=data['body'],
           unsent_dir=Path('state/unsent'))
"
```

Pipe the `{'subject': ..., 'body': ...}` dict as JSON.

### Step 8 — Record run

Skip if `--dry-run`.

Record `finished_at = datetime.now(timezone.utc).isoformat()`.
Compute `run_seconds = (datetime.fromisoformat(finished_at) - datetime.fromisoformat(started_at)).total_seconds()`.

```bash
.venv/bin/python -c "
from helpers.state import RunsStore
from pathlib import Path
import json, sys
data = json.load(sys.stdin)
RunsStore(Path('state/runs.jsonl')).record(
    started_at=data['started_at'],
    finished_at=data['finished_at'],
    source_status=data['source_status'],
    listing_counts=data['listing_counts'],
)
"
```

Pipe:
```json
{
  "started_at": "2026-05-25T07:00:00+00:00",
  "finished_at": "2026-05-25T07:01:42+00:00",
  "source_status": { "zillow": "ok", "redfin": "ok", "realtor": "ok", "craigslist": "ok" },
  "listing_counts": { "raw": 28, "after_dedup": 22, "after_rules": 14, "scored": 14 }
}
```

## Error handling

- Watchlist parse failure: stop; email the parse error (subject: `re-hunter — watchlist parse error`).
- Per-source failure: continue; record in `source_status`.
- Email send failure: handled by `send_email.py` (dumps to `state/unsent/`).
- Judge unreachable: should not happen (you are the judge). Default all scores to 3;
  suffix subject with `(judge offline)`.
```

- [ ] **Step 2: Commit**

```bash
git add skill/SKILL.md
git commit -m "feat: add re-hunter skill document"
```

---

## Task 8: Slash Command

**Files:**
- Create: `~/.claude/commands/re-hunt.md`

- [ ] **Step 1: Create the slash command**

```markdown
---
description: Run the re-hunter skill. Optionally pass --dry-run to preview without writing state or sending email.
---

Invoke the `re-hunter` skill. Pass through any `--dry-run` argument from the user input verbatim.
```

- [ ] **Step 2: Verify the command file exists**

```bash
cat ~/.claude/commands/re-hunt.md
```

Expected: the file content above is printed.

- [ ] **Step 3: Verify the command is discoverable**

In Claude Code, type `/re-hunt` and confirm the command appears in the autocomplete list.
If it does not appear, restart Claude Code — the commands directory is scanned at startup.

---

## Task 9: End-to-End Dry-Run Validation

**Goal:** Confirm the pipeline runs without crashing and produces readable output.

- [ ] **Step 1: Run the full test suite one final time**

```bash
.venv/bin/pytest -v
```

Expected: all tests pass

- [ ] **Step 2: Invoke `/re-hunt --dry-run`**

Type `/re-hunt --dry-run` in Claude Code (or invoke the `re-hunter` skill with `--dry-run`).

The skill will:
1. Parse `watchlist.md` → 1 profile ("Austin TX starter home")
2. Query Zillow, Redfin, Realtor.com, Craigslist via WebSearch for the Austin profile
3. Dedup, filter, score
4. Print subject + body to stdout (no state writes, no email)

Verify the output contains:
- A subject line starting with `re-hunter —`
- At least one of: `=== ACT NOW ===`, `=== WORTH A LOOK ===`, `=== ON THE RADAR ===`,
  or `Nothing notable this run.`
- A `--- Sources ---` footer with status for each source

- [ ] **Step 3: Final commit**

```bash
git add -A
git status  # confirm only expected files are staged
git commit -m "feat: complete re-hunter v1 implementation"
```

---

## Post-Implementation: Scheduling

After the dry-run is confirmed working, use `/schedule` to set up the morning and evening runs:

```
/schedule re-hunt morning run at 7am daily
/schedule re-hunt evening run at 7pm daily
```

The `schedule` skill will create the recurring remote agents. Set up `secrets/smtp_password.txt` with your Yahoo Mail app password before the first live (non-dry-run) run.
```
