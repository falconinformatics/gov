from pathlib import Path

import pytest

from gov import Dataset, read_csv, to_numeric

POPULATION_CSV = (
    "region,year,population,households\n"
    'North,2020,"1,204,500",480100\n'
    'North,2024,"1,251,300",501900\n'
    "South,2020,987200,401000\n"
    "South,2024,970450,..\n"
)


@pytest.fixture
def population_file(tmp_path: Path) -> Path:
    path = tmp_path / "population.csv"
    path.write_text(POPULATION_CSV, encoding="utf-8")
    return path


@pytest.fixture
def population(population_file: Path) -> Dataset:
    return to_numeric(read_csv(population_file), "population", "households")
