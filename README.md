# GOV – Python Library for Government Open Data Analysis

GOV is an open-source Python library developed by Falcon Informatics to support
the processing, exploration and statistical analysis of publicly available
government data: population, households, the economy, public expenditure,
employment and similar open datasets.

It helps developers, researchers and data analysts load these datasets, clean
the conventions portals use for missing or formatted figures, and turn them
into reproducible statistical outputs.

Version 0.0.1 (pre-alpha). Python 3.9 or newer, no third-party dependencies,
no network access.

> GOV is an independent software project and is not affiliated with, endorsed
> by, or officially connected to any government authority.

## Project status

This project is under active development by Falcon Informatics. Version 0.0.1
is the first public release. It covers the core workflow of loading, cleaning,
describing, comparing and reporting on tabular government data, so the
foundations can be settled before the library grows.

We plan to add more data formats, analysis functions and indicators in
upcoming releases. Because the API is still pre-alpha, details may change
between early versions. Feedback and suggestions are welcome through the
[issue tracker](https://github.com/falconinformatics/gov/issues).

## Install

```
pip install gov
```

## Usage

```python
from pathlib import Path

from gov import aggregate, change_between, percentage, rank, rate_per, read_csv, report, to_numeric

Path("population.csv").write_text(
    "region,year,population,households\n"
    'North,2020,"1,204,500",480100\n'
    'North,2024,"1,251,300",501900\n'
    "South,2020,987200,401000\n"
    "South,2024,970450,..\n",
    encoding="utf-8",
)

data = to_numeric(read_csv("population.csv"), "population", "households")

print(report(data))

totals = aggregate(data, by="year", value="population", how="sum")
print(totals)

growth = change_between(data, key="region", period="year", value="population", start=2020, end=2024)
print(rank({region: row["percent_change"] for region, row in growth.items()}))

print(round(percentage(1_251_300, totals["2024"]), 1))
print(rate_per(312, 1_251_300))
```

Output:

```
4 rows x 4 columns

Column      Count  Missing          Mean        Median         Min           Max     Std dev
----------  -----  -------  ------------  ------------  ----------  ------------  ----------
population      4        0  1,103,362.50  1,095,850.00  970,450.00  1,251,300.00  145,228.28
households      3        1    461,000.00    480,100.00  401,000.00    501,900.00   53,092.47
{'2020': 2191700.0, '2024': 2221750.0}
[('North', 3.8854296388542964), ('South', -1.6967179902755267)]
56.3
24.934068568688563
```

`read_csv` keeps every value as text, so `"1,204,500"` and `".."` survive
loading unchanged; `to_numeric` then turns them into `1204500.0` and `None`.

## What is in 0.0.1

**Data preparation**

| Function | What it does |
|---|---|
| `read_csv(path, delimiter=None, encoding="utf-8-sig")` | Loads a CSV into a `Dataset`. Detects `,` `;` tab or `\|` delimiters, strips the Excel byte-order mark, whitespace and blank lines. |
| `to_numeric(dataset, *columns, decimal=".", errors="raise")` | Converts columns to numbers. Use `decimal=","` for files written as `1.234,5`; `errors="missing"` turns unreadable values into `None`. |
| `parse_number(value, decimal=".")` | Reads one value: thousands separators, `12.5%` (gives `12.5`), `(300)` (gives `-300.0`). |
| `is_missing(value)` / `MISSING_MARKERS` | Recognises `None`, NaN and placeholders such as `..`, `:`, `x`, `-`, `n/a`. |
| `drop_missing(dataset, *columns)` | Keeps rows with no missing value in the given columns. |

`Dataset` is an immutable table: `columns`, `rows`, `column(name)`, `select()`,
`where()`, `filter()`, `head()`, `with_column()` and `Dataset.from_records()`.
Every operation returns a new `Dataset`.

**Statistical analysis**: `describe(values)` (count, missing, sum, mean,
median, min, max, sample standard deviation), `frequency`, `distribution`
(percentages), `percentage`, `ratio`, `percent_change`.

**Demographic and economic indicators**: `rate_per` (per 100,000 by default),
`per_capita`, `dependency_ratio`, `sex_ratio`, `average_household_size`,
`unemployment_rate`, `cagr`. Percentages are returned on a 0–100 scale.

**Comparative analysis**: `aggregate(dataset, by, value, how)` with sum, mean,
median, min, max or count; `change_between(...)` for the change between two
periods per region or category; `rank(mapping)`.

**Reporting**: `summarize(dataset, columns=None)`, `format_summary(summary)`
and `report(dataset)` for a plain-text summary table.

**Errors**: all derive from `GovError`. `ColumnNotFoundError` (also a
`KeyError`) suggests close column names; `DataFormatError` (also a
`ValueError`) is raised for malformed files, unreadable numbers and duplicate
period rows. Wrong argument types raise `TypeError`, and a zero denominator
raises `ZeroDivisionError`.

## Credits

Author: Zabiullah Khan, Syeda Zoya, Juveria Talha, Insiya Maryam, Raju Kumar Allam, Sasi Kumar A

Maintainer: Falcon Informatics

## License

To be decided.
