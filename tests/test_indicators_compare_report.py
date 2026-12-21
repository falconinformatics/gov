import math

import pytest

from gov import (
    DataFormatError,
    Dataset,
    aggregate,
    average_household_size,
    cagr,
    change_between,
    dependency_ratio,
    format_summary,
    per_capita,
    rank,
    rate_per,
    report,
    sex_ratio,
    summarize,
    unemployment_rate,
)


class TestIndicators:
    def test_values(self) -> None:
        assert rate_per(50, 1_000_000) == 5.0
        assert rate_per(3, 300, per=100) == 1.0
        assert per_capita(-2_000_000, 1_000_000) == -2.0
        assert dependency_ratio(young=300, old=200, working_age=1000) == 50.0
        assert sex_ratio(males=980, females=1000) == 98.0
        assert average_household_size(population=1000, households=400) == 2.5
        assert unemployment_rate(unemployed=50, labour_force=1000) == 5.0
        assert math.isclose(cagr(100, 121, 2), 10.0)

    @pytest.mark.parametrize(
        "call, error",
        [
            (lambda: rate_per(1, 0), ValueError),
            (lambda: rate_per(-1, 10), ValueError),
            (lambda: per_capita(1, -5), ValueError),
            (lambda: dependency_ratio(1, 1, 0), ValueError),
            (lambda: unemployment_rate(20, 10), ValueError),
            (lambda: cagr(0, 10, 2), ValueError),
            (lambda: cagr(10, 20, 0), ValueError),
            (lambda: sex_ratio("10", 10), TypeError),
            (lambda: average_household_size(None, 10), TypeError),
        ],
    )
    def test_invalid_inputs(self, call, error: type) -> None:  # type: ignore[no-untyped-def]
        with pytest.raises(error):
            call()


class TestAggregate:
    def test_sum_by_year(self, population: Dataset) -> None:
        assert aggregate(population, by="year", value="population") == {"2020": 2191700.0, "2024": 2221750.0}

    @pytest.mark.parametrize(
        "how, expected",
        [("mean", 440550.0), ("median", 440550.0), ("min", 401000.0), ("max", 480100.0), ("count", 2)],
    )
    def test_other_aggregations_skip_missing(self, population: Dataset, how: str, expected: float) -> None:
        assert aggregate(population, by="year", value="households", how=how)["2020"] == expected

    def test_group_with_only_missing_values(self, population: Dataset) -> None:
        result = aggregate(population.where("region", "South").where("year", "2024"), by="year", value="households")
        assert result == {"2024": None}

    def test_rejects_unknown_how_and_text_values(self, population: Dataset) -> None:
        with pytest.raises(ValueError):
            aggregate(population, by="year", value="population", how="total")
        with pytest.raises(TypeError, match="to_numeric"):
            aggregate(population, by="year", value="region")


class TestChangeBetween:
    def test_change_per_region(self, population: Dataset) -> None:
        result = change_between(population, key="region", period="year", value="population", start=2020, end=2024)
        assert result["North"] == {
            "start": 1204500.0,
            "end": 1251300.0,
            "change": 46800.0,
            "percent_change": pytest.approx(3.8854296),
        }
        assert result["South"]["change"] == -16750.0

    def test_missing_value_gives_none(self, population: Dataset) -> None:
        result = change_between(population, key="region", period="year", value="households", start="2020", end="2024")
        assert result["South"] == {"start": 401000.0, "end": None, "change": None, "percent_change": None}

    def test_numeric_period_column_matches_int(self) -> None:
        data = Dataset(["k", "year", "v"], [["a", 2020.0, 10], ["a", 2021.0, 15]])
        assert change_between(data, key="k", period="year", value="v", start=2020, end=2021)["a"]["change"] == 5

    def test_zero_start_has_no_percent_change(self) -> None:
        data = Dataset(["k", "year", "v"], [["a", "1", 0], ["a", "2", 5]])
        assert change_between(data, key="k", period="year", value="v", start=1, end=2)["a"]["percent_change"] is None

    def test_duplicate_rows_raise(self) -> None:
        data = Dataset(["k", "year", "v"], [["a", "1", 1], ["a", "1", 2]])
        with pytest.raises(DataFormatError, match="More than one row"):
            change_between(data, key="k", period="year", value="v", start=1, end=2)


def test_rank() -> None:
    assert rank({"a": 2, "b": None, "c": 5}) == [("c", 5), ("a", 2)]
    assert rank({"a": 2, "c": 5}, descending=False) == [("a", 2), ("c", 5)]
    with pytest.raises(TypeError):
        rank([("a", 1)])  # type: ignore[arg-type]


class TestReport:
    def test_summarize_picks_numeric_columns(self, population: Dataset) -> None:
        summary = summarize(population)
        assert list(summary) == ["population", "households"]
        assert summary["households"]["missing"] == 1

    def test_summarize_named_text_column_raises(self, population: Dataset) -> None:
        with pytest.raises(TypeError, match="Column 'region'"):
            summarize(population, ["region"])

    def test_report_text(self, population: Dataset) -> None:
        text = report(population)
        assert text.startswith("4 rows x 4 columns")
        assert "population" in text and "1,103,362.50" in text
        assert "Std dev" in text

    def test_format_summary_empty(self) -> None:
        assert format_summary({}) == "No numeric columns to summarise."

    def test_bad_arguments(self, population: Dataset) -> None:
        with pytest.raises(TypeError):
            summarize("data")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            summarize(population, "population")
