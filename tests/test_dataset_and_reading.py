from pathlib import Path

import pytest

import gov
from gov import ColumnNotFoundError, DataFormatError, Dataset, GovError, read_csv


def test_every_public_name_is_importable() -> None:
    for name in gov.__all__:
        assert hasattr(gov, name), name


class TestDataset:
    def test_basic_access(self) -> None:
        data = Dataset(["a", "b"], [[1, "x"], [2, "y"]])
        assert len(data) == 2
        assert data.columns == ["a", "b"]
        assert data.column("a") == [1, 2]
        assert data.rows == [{"a": 1, "b": "x"}, {"a": 2, "b": "y"}]

    def test_from_records_fills_missing_keys(self) -> None:
        data = Dataset.from_records([{"a": 1}, {"b": 2}])
        assert data.columns == ["a", "b"]
        assert data.rows == [{"a": 1, "b": None}, {"a": None, "b": 2}]

    def test_operations_return_new_datasets(self) -> None:
        data = Dataset(["a", "b"], [[1, "x"], [2, "y"], [3, "x"]])
        assert data.select("b").columns == ["b"]
        assert data.where("b", "x").column("a") == [1, 3]
        assert data.filter(lambda row: row["a"] > 1).column("a") == [2, 3]
        assert data.head(1).column("a") == [1]
        assert data.with_column("a", [9, 9, 9]).column("a") == [9, 9, 9]
        assert data.with_column("c", [0, 0, 0]).columns == ["a", "b", "c"]
        assert data.column("a") == [1, 2, 3]

    def test_mutating_a_row_does_not_change_the_dataset(self) -> None:
        data = Dataset(["a"], [[1]])
        data.rows[0]["a"] = 99
        assert data.column("a") == [1]

    def test_unknown_column_suggests_close_matches(self) -> None:
        data = Dataset(["population", "region"], [])
        with pytest.raises(ColumnNotFoundError) as info:
            data.column("populaton")
        assert info.value.suggestions == ["population"]
        assert str(info.value) == "Column 'populaton' not found. Did you mean: population?"
        assert isinstance(info.value, KeyError) and isinstance(info.value, GovError)

    @pytest.mark.parametrize(
        "columns, error",
        [([], ValueError), ("ab", TypeError), (["a", "a"], DataFormatError), (["a", " "], DataFormatError), ([1], TypeError)],
    )
    def test_bad_columns_are_rejected(self, columns: object, error: type) -> None:
        with pytest.raises(error):
            Dataset(columns, [])  # type: ignore[arg-type]

    def test_row_width_must_match(self) -> None:
        with pytest.raises(DataFormatError, match="Row 1 has 1 values; expected 2"):
            Dataset(["a", "b"], [[1]])

    def test_bad_arguments(self) -> None:
        data = Dataset(["a"], [[1]])
        with pytest.raises(TypeError):
            data.column(None)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            data.select()
        with pytest.raises(ValueError):
            data.head(-1)
        with pytest.raises(TypeError):
            data.filter("not callable")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            data.with_column("a", [1, 2])


class TestReadCsv:
    def test_reads_values_as_stripped_text(self, population_file: Path) -> None:
        data = read_csv(population_file)
        assert data.columns == ["region", "year", "population", "households"]
        assert data.column("population")[0] == "1,204,500"
        assert len(data) == 4

    @pytest.mark.parametrize("delimiter", [";", "\t", "|"])
    def test_detects_delimiter(self, tmp_path: Path, delimiter: str) -> None:
        path = tmp_path / "data.csv"
        path.write_text(f"region{delimiter}value\nNorth{delimiter}1\n", encoding="utf-8")
        assert read_csv(path).rows == [{"region": "North", "value": "1"}]

    def test_strips_excel_byte_order_mark_and_blank_lines(self, tmp_path: Path) -> None:
        path = tmp_path / "data.csv"
        path.write_text("\ufeffregion, value \n\nNorth, 1\n\n", encoding="utf-8")
        assert read_csv(path).rows == [{"region": "North", "value": "1"}]

    def test_single_column_file(self, tmp_path: Path) -> None:
        path = tmp_path / "data.csv"
        path.write_text("region\nNorth\n", encoding="utf-8")
        assert read_csv(path).column("region") == ["North"]

    def test_ragged_line_reports_line_number(self, tmp_path: Path) -> None:
        path = tmp_path / "data.csv"
        path.write_text("a,b\n1,2\n3\n", encoding="utf-8")
        with pytest.raises(DataFormatError, match="Line 3"):
            read_csv(path)

    def test_empty_file(self, tmp_path: Path) -> None:
        path = tmp_path / "data.csv"
        path.write_text("\n\n", encoding="utf-8")
        with pytest.raises(DataFormatError, match="empty"):
            read_csv(path)

    def test_bad_arguments(self, population_file: Path) -> None:
        with pytest.raises(TypeError):
            read_csv(None)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            read_csv(population_file, delimiter=";;")
        with pytest.raises(FileNotFoundError):
            read_csv(population_file.parent / "missing.csv")
