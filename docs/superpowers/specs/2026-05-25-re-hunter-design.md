# re-hunter Design Spec
*2026-05-25*

## Overview

re-hunter is a Claude-skill-driven pipeline that monitors residential real estate listings across Zillow, Redfin, Realtor.com, and Craigslist, scores them for deal quality, and emails a tiered summary. It mirrors the architecture of the deal-hunter skill (`~/Desktop/repos/deal-hunter`) but is purpose-built for residential/SFH purchases with future rental potential, rather than general consumer goods.

The user's goal: find underpriced SFH deals to buy as a primary residence, then eventually convert to a rental.

---

## Repository

**Location:** `~/Desktop/repos/re-hunter/` — standalone repo, no shared code with deal-hunter.

**Slash command:** `/re-hunt` → `~/.claude/commands/re-hunt.md` → invokes the `re-hunter` skill.  
**Scheduling:** the `schedule` skill manages morning/evening runs (same pattern as deal-hunter).

---

## Watchlist Format (`watchlist.md`)

One Markdown block per search profile. YAML-like key/value pairs under a `## Profile Name` heading.

### Required fields (all profiles)
| Field | Type | Description |
|-------|------|-------------|
| `type` | string | Always `buy` (only type supported in v1) |
| `location` | string | City, State (e.g., `Austin, TX`) |
| `max_price` | integer | Hard ceiling in USD |
| `min_beds` | integer | Minimum bedroom count |
| `min_baths` | float | Minimum bathroom count (e.g., `1.5`) |
| `sources` | list | Subset of `zillow`, `redfin`, `realtor`, `craigslist` |

### Optional fields
| Field | Type | Description |
|-------|------|-------------|
| `zipcodes` | list | Comma-separated zip codes; if omitted, search uses `location` broadly |
| `min_sqft` | integer | Minimum square footage |
| `notes` | string | Free-text guidance for the LLM judge (neighborhood preferences, condition tolerance, etc.) |

### Example

```markdown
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

---

## Config (`config.toml`)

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

---

## File Layout

```
re-hunter/
├── watchlist.md
├── config.toml
├── pyproject.toml
├── skill/
│   └── SKILL.md
├── helpers/
│   ├── __init__.py
│   ├── watchlist.py        # parse watchlist.md → SearchProfile objects
│   ├── rules.py            # hard-filter Listing objects against a SearchProfile
│   ├── state.py            # SeenStore, PricesStore, RunsStore (JSONL-backed)
│   ├── email_render.py     # render email subject + body from ScoredListing list
│   └── send_email.py       # SMTP send via smtplib; dump to state/unsent/ on failure
├── state/                  # gitignored; runtime JSONL
│   ├── seen.jsonl
│   ├── prices.jsonl
│   └── runs.jsonl
├── secrets/                # gitignored
│   └── smtp_password.txt
├── docs/
│   └── superpowers/
│       └── specs/
│           └── 2026-05-25-re-hunter-design.md
└── tests/
    ├── test_watchlist.py
    ├── test_rules.py
    └── test_state.py
```

---

## Data Model

### `SearchProfile`
```python
@dataclass
class SearchProfile:
    name: str           # heading text from watchlist
    location: str
    zipcodes: list[str] # empty list = city-level search
    max_price: int
    min_beds: int
    min_baths: float
    min_sqft: int | None
    sources: list[str]
    notes: str
    profile_hash: str   # MD5 of raw_block for change detection
    raw_block: str
```

### `Listing`
```python
@dataclass
class Listing:
    source: str
    listing_id: str     # MD5 of URL
    address: str | None
    price: int | None
    beds: float | None
    baths: float | None
    sqft: int | None
    zestimate: int | None        # Zillow/Redfin AVM if visible in snippet
    dom: int | None              # days on market if visible
    price_cuts: int | None       # number of price reductions if visible
    url: str
    description: str             # raw snippet text
```

### `ScoredListing`
```python
@dataclass
class ScoredListing:
    profile_name: str
    listing: Listing
    score: int          # 1–5
    rationale: str
    typical_price: int | None   # recent $/sqft × sqft for the area, if calculable
```

---

## Pipeline

### Step 1 — Load inputs
Parse `watchlist.md` and `config.toml`.

### Step 2 — Query sources

For each `(profile, source)` where the source is enabled in config and listed in the profile's `sources`:

Build 2–3 query strings:
- **General:** `site:<domain> "<location>" house <min_beds> bed <min_baths> bath under <max_price>`  
  (if zipcodes specified, substitute the first zip for `<location>` and run one query per zip)
- **Price drop focused:** `site:<domain> "<location>" house price reduced under <max_price>`
- **DOM focused:** `site:<domain> "<location>" house days on market under <max_price>`

Source domains:
- `zillow` → `zillow.com`
- `redfin` → `redfin.com`
- `realtor` → `realtor.com`
- `craigslist` → `craigslist.org`

Use `WebSearch` tool. Take top 10 results per query. Parse each result into a `Listing`:
- `listing_id` = MD5 of `url`
- `price`, `beds`, `baths`, `sqft`, `zestimate`, `dom`, `price_cuts` — extract from title + snippet using regex/heuristics; leave `None` if not parseable
- Drop results where `price` is `None` (no price signal at all)

Catch and record per-source errors. Never let one source kill the run.

### Step 3 — Dedup

`SeenStore` (JSONL at `state/seen.jsonl`), keyed on `(source, listing_id)`.  
Filter to only fresh listings.

### Step 4 — Rules filter

Hard filters per profile:
- `listing.price > profile.max_price` → drop
- `listing.beds < profile.min_beds` (when parseable) → drop
- `listing.baths < profile.min_baths` (when parseable) → drop
- `listing.sqft < profile.min_sqft` (when parseable and `min_sqft` set) → drop

Fields that could not be parsed from the snippet are not filtered on (benefit of the doubt; judge handles them).

### Step 5 — LLM judge

For each surviving listing, look up recent comparables from `PricesStore` (last 90 days, same profile).

Score the listing 1–5 using this rubric (verbatim — do not re-interpret):

| Score | Meaning |
|-------|---------|
| **5** | Significantly below Zestimate/market AND strong rental yield (≥6% gross) AND motivated-seller signals (DOM >30 or price cuts). Notify immediately. |
| **4** | Below market OR good rental yield with a reasonable price. Worth a serious look. |
| **3** | Fairly priced, meets criteria. Only interesting if actively shopping. |
| **2** | Marginal fit OR at/above market with no compelling angle. |
| **1** | Over budget, missing key criteria, or junk that slipped past rules. |

**Rental yield heuristic:** estimate market monthly rent for `(location, beds)` using Claude's knowledge plus any snippet data. Compute `(estimated_monthly_rent × 12) / price`. Gross yield ≥ 6% is "strong."

**Motivated-seller signals:** DOM >30 days OR any mention of price reduction in snippet → note in rationale; treat as a positive signal when scoring.

Output strict JSON per listing:
```json
{
  "score": 4,
  "rationale": "Listed at $389k vs. Zestimate of $415k (-6%). 3/2 in 78702. Estimated rent $2,200/mo → 6.8% gross yield. No price cuts listed; DOM unknown.",
  "typical_price": 405000
}
```

`typical_price` = median recent sale price from `PricesStore` if ≥3 comparables exist, else `null`.

### Step 6 — Persist

For every scored listing (all scores):
- Append to `state/prices.jsonl` via `PricesStore.add(profile_name, listing, scored_listing.typical_price)`.
- Append `(source, listing_id)` to `state/seen.jsonl` via `SeenStore.add(...)`.

Skip if `--dry-run`.

### Step 7 — Render and send

Email tiers:
- **Act now** — score 5
- **Worth a look** — score 4
- **On the radar** — score 3

Each entry: address (or URL if no address), price, beds/baths/sqft (where known), score rationale, link.

Footer: source status, run duration, listing counts (raw → dedup → rules → scored).

If `--dry-run`: print subject + body to stdout instead of sending.

Otherwise send via SMTP (`smtplib`). On send failure, dump to `state/unsent/` for manual retry.

### Step 8 — Record run

Append to `state/runs.jsonl`: `started_at`, `finished_at`, `source_status`, `listing_counts`.

Skip if `--dry-run`.

---

## Error Handling

- **Watchlist parse failure:** stop; email parse error (subject: `re-hunter — watchlist parse error`).
- **Per-source failure:** continue; record in `source_status`.
- **Email send failure:** dump to `state/unsent/`; handled by `send_email.py`.
- **Judge unreachable:** should not happen (Claude is the judge). Default score 3 if structurally broken; suffix subject with `(judge offline)`.

---

## Skill Interface

**`skill/SKILL.md`** — the `re-hunter` skill document. Invoked by `/re-hunt`.

**Arguments:**
- `--dry-run` — skip state writes and email; print rendered output to stdout.

**Skill description:**
```
name: re-hunter
description: Use when invoked by /re-hunt or by the scheduled morning/evening run. Reads watchlist.md, queries enabled sources for each profile, judges candidates 1-5 on price vs. market, motivated-seller signals, and rental yield, then emails a tiered summary.
```

---

## Tests

| File | Coverage |
|------|----------|
| `tests/test_watchlist.py` | Parse valid profiles; missing required fields; optional fields absent |
| `tests/test_rules.py` | Filter: over max_price; under min_beds; under min_baths; under min_sqft; None fields pass through |
| `tests/test_state.py` | SeenStore: add/contains/dedupe; PricesStore: add/recent_for; RunsStore: record |

No email or WebSearch tests (external I/O; tested manually via `--dry-run`).

---

## Out of Scope (v1)

- Playwright-based Zillow scraper (pure web-search only)
- Rental-specific watchlist type (all profiles are `buy`)
- HOA / property tax filtering (no reliable snippet data source)
- School district filtering
- Mobile notifications (email only)
