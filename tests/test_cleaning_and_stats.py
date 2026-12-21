import math

import pytest

from gov import (
    DataFormatError,
    Dataset,
    describe,
    distribution,
    drop_missing,
    frequency,
    is_missing,
    parse_number,
    percent_change,
    percentage,
    ratio,
    to_numeric,
)


class TestParseNumber:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("42", 42.0),
            (" 1,204,500 ", 1204500.0),
            ("12.5%", 12.5),
            ("(300)", -300.0),
            ("-7.25", -7.25),
            ("1 000", 1000.0),
            (3, 3.0),
            (2.5, 2.5),
        ],
    )
    def test_reads_common_formats(self, raw: object, expected: float) -> None:
        assert parse_number(raw) == expected  # type: ignore[arg-type]

    def test_decimal_comma(self) -> None:
        assert parse_number("1.234,5", decimal=",") == 1234.5

    @pytest.mark.parametrize("marker", [None, "", "  ", "..", ":", "x", "X", "-", "N/A", "null", float("nan")])
    def test_missing_markers_give_none(self, marker: object) -> None:
        assert is_missing(marker)
        assert parse_number(marker) is None  # type: ignore[arg-type]

    @pytest.mark.parametrize("raw", ["abc", "1.2.3", "inf", "12 apples"])
    def test_unreadable_text_raises(self, raw: str) -> None:
        with pytest.raises(DataFormatError):
            parse_number(raw)

    @pytest.mark.parametrize("raw", [True, ["1"], object()])
    def test_wrong_types_raise(self, raw: object) -> None:
        with pytest.raises(TypeError):
            parse_number(raw)  # type: ignore[arg-type]

    def test_bad_decimal_mark(self) -> None:
        with pytest.raises(ValueError):
            parse_number("1", decimal=";")


class TestToNumeric:
    def test_converts_named_columns_only(self) -> None:
        data = to_numeric(Dataset(["name", "n"], [["a", "1,000"], ["b", ".."]]), "n")
        assert data.column("n") == [1000.0, None]
        assert data.column("name") == ["a", "b"]

    def test_error_names_column_and_row(self) -> None:
        data = Dataset(["n"], [["1"], ["oops"]])
        with pytest.raises(DataFormatError, match="Column 'n', row 2"):
            to_numeric(data, "n")

    def test_errors_missing_replaces_bad_values(self) -> None:
        data = Dataset(["n"], [["1"], ["oops"]])
        assert to_numeric(data, "n", errors="missing").column("n") == [1.0, None]

    def test_bad_arguments(self) -> None:
        data = Dataset(["n"], [["1"]])
        with pytest.raises(ValueError):
            to_numeric(data)
        with pytest.raises(ValueError):
            to_numeric(data, "n", errors="ignore")
        with pytest.raises(TypeError):
            to_numeric([["1"]], "n")  # type: ignore[arg-type]


def test_drop_missing() -> None:
    data = Dataset(["a", "b"], [[1, None], [2, "p"], [None, "q"]])
    assert drop_missing(data, "a").column("a") == [1, 2]
    assert drop_missing(data).column("a") == [2]


class TestDescribe:
    def test_statistics(self) -> None:
        result = describe([1, 2, 3, 4, None])
        assert result["count"] == 4
        assert result["missing"] == 1
        assert result["sum"] == 10
        assert result["mean"] == 2.5
        assert result["median"] == 2.5
        assert (result["min"], result["max"]) == (1, 4)
        assert math.isclose(result["stdev"], 1.2909944487)

    def test_single_value_has_no_stdev(self) -> None:
        assert describe([5])["stdev"] is None

    def test_all_missing(self) -> None:
        result = describe([None, ".."])
        assert result["count"] == 0 and result["missing"] == 2 and result["mean"] is None

    def test_text_values_point_to_to_numeric(self) -> None:
        with pytest.raises(TypeError, match="to_numeric"):
            describe(["1", "2"])

    def test_rejects_a_bare_string(self) -> None:
        with pytest.raises(TypeError):
            describe("123")


def test_frequency_and_distribution() -> None:
    values = ["urban", "rural", "urban", None, "urban", "rural"]
    assert frequency(values) == {"urban": 3, "rural": 2}
    assert distribution(values) == {"urban": 60.0, "rural": 40.0}
    assert distribution([]) == {}


class TestRatios:
    def test_values(self) -> None:
        assert percentage(25, 200) == 12.5
        assert ratio(3, 4) == 0.75
        assert percent_change(200, 250) == 25.0
        assert percent_change(-200, -100) == 50.0

    @pytest.mark.parametrize("call", [lambda: percentage(1, 0), lambda: ratio(1, 0), lambda: percent_change(0, 5)])
    def test_zero_denominator(self, call) -> None:  # type: ignore[no-untyped-def]
        with pytest.raises(ZeroDivisionError):
            call()

    @pytest.mark.parametrize("bad", [None, "10", True])
    def test_non_numbers(self, bad: object) -> None:
        with pytest.raises(TypeError):
            percentage(bad, 10)  # type: ignore[arg-type]

    def test_non_finite(self) -> None:
        with pytest.raises(ValueError):
            ratio(float("inf"), 2)
