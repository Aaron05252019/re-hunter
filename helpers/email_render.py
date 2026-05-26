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
