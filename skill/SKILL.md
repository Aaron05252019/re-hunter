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
