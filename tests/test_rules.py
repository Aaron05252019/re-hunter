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
