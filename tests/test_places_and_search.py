import pytest

import gov
from gov.categories import CATEGORIES, classify
from gov.places import CONTINENTS, get_country
from gov.sources import all_sources, get_source, sources_for
from gov.catalog import make_scope


class TestPlaces:
    def test_every_continent_has_countries(self):
        assert all(gov.countries(c) for c in CONTINENTS)
        assert len(gov.countries()) >= 240

    @pytest.mark.parametrize("name", ["India", "IND", "in", "india"])
    def test_country_by_name_or_code(self, name):
        assert get_country(name).iso3 == "IND"

    def test_drill_down(self):
        assert "Telangana" in gov.states("India")
        assert "Hyderabad" in {c.name for c in gov.cities("India", "Telangana")}

    def test_unknown_country(self):
        with pytest.raises(gov.PlaceNotFoundError):
            get_country("Atlantis")


class TestCategories:
    @pytest.mark.parametrize("title, category", [
        ("Access to electricity (% of population)", "energy"),
        ("Unemployment, total (% of total labor force)", "work"),
        ("Primary school enrolment", "education"),
        ("Hospital beds (per 1,000 people)", "health"),
        ("Kriminalität in Berlin", "safety"),
        ("Zzz", "other"),
    ])
    def test_classify(self, title, category):
        assert classify(title) == category

    def test_most_categories_have_indicators(self):
        found = {c.key for c in CATEGORIES if get_source("worldbank").search(make_scope("", category=c.key), 1, 0).total}
        assert len(found) >= len(CATEGORIES) - 1


class TestSearch:
    @pytest.mark.parametrize("query, code", [("population", "SP.POP.TOTL"), ("inflation", "FP.CPI.TOTL.ZG"), ("life expectancy", "SP.DYN.LE00.IN")])
    def test_well_known_series_come_first(self, query, code):
        assert get_source("worldbank").search(make_scope(query), 5, 0).items[0].id == f"worldbank:{code}"

    def test_pages_do_not_overlap(self):
        source, scope = get_source("worldbank"), make_scope("water")
        first, second = source.search(scope, 10, 0), source.search(scope, 10, 10)
        assert first.total == second.total
        assert not {d.id for d in first.items} & {d.id for d in second.items}

    def test_local_scope_uses_local_sources(self):
        keys = {s.key for s in sources_for(make_scope("", country="India", state="Telangana"))}
        assert "telangana" in keys and "worldbank" not in keys

    def test_country_scope_leaves_out_other_countries(self):
        assert all(s.country in (None, "", "IND") for s in sources_for(make_scope("", country="India")))

    def test_source_keys_are_unique(self):
        keys = [s.key for s in all_sources()]
        assert len(keys) == len(set(keys)) and len(keys) > 60

    def test_bad_dataset_id(self):
        with pytest.raises((gov.GovError, ValueError)):
            gov.load("nonsense")


def test_world_bank_falls_back_to_all_countries(monkeypatch):
    from gov.sources import indicators

    def answer(url, *args, **options):
        if "/all/" not in url:
            raise gov.SourceError("api.worldbank.org has a problem at the moment (error 503).")
        return [{"pages": 1}, [{"countryiso3code": code, "date": "2020", "value": 1.5} for code in ("IND", "KEN", "EMU")]]

    monkeypatch.setattr(indicators, "get_json", answer)
    data = gov.load("worldbank:SP.POP.TOTL", country="India")
    assert [row["code"] for row in data] == ["IND"]


def test_browsing_mixes_subjects_and_searching_keeps_the_order():
    from gov.catalog import _take_turns

    def made(source, *categories):
        return [gov.DatasetInfo(id=f"{source}:{i}", title="", source=source, category=c) for i, c in enumerate(categories)]

    lists = [made("a", "population", "population", "health"), made("b", "population", "work")]
    assert [d.category for d in _take_turns(lists, vary=True)][:3] == ["population", "work", "health"]
    assert [d.id for d in _take_turns(lists, vary=False)] == ["a:0", "b:0", "a:1", "b:1", "a:2"]


def test_browsing_arcgis_does_not_search_for_one_subject(monkeypatch):
    from gov.sources import portals

    asked = []
    monkeypatch.setattr(portals, "get_json", lambda url, params, **o: asked.append(params["q"]) or {"numberMatched": 0, "features": []})
    get_source("arcgis").search(make_scope(""), 5, 0)
    assert "population" not in asked[0]
