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
