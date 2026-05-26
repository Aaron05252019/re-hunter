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


def test_missing_type_field_raises():
    bad = "## Test\n- location: Austin, TX\n- max_price: 300000\n- min_beds: 2\n- min_baths: 1\n- sources: zillow\n"
    with pytest.raises(ValueError, match="type"):
        parse_watchlist(bad)
