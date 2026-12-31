<p align="center"><img src="https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/logo.png" alt="gov" width="360"></p>

# gov – Python Library for Government Open Data Analysis

gov is an open-source Python library developed by [Falcon Informatics](mailto:info@falconinformatics.com) to find, open, chart and analyse government open data from all over the world.

Government authorities and public institutions publish open datasets on population, the economy, public spending, education, health, employment, transport and much more, but each portal works differently. gov brings them into one place. You can use it in two ways:

- **In the browser:** explore data by continent, country, state and city, see it as tables and charts, and work in Python notebooks.
- **In Python:** search, load, clean, analyse and chart the same data from your own scripts.

![The Explore page, with a world map, filters and a list of datasets](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/explore.png)

## Get started

**1. Install gov**

```
pip install gov
```

**2. Start it**

```
python -m gov
```

Your browser opens with gov running on your own computer. Notebooks are saved in the folder you start it from. Press `Ctrl+C` in the terminal to stop.

| Command | What it does |
|---|---|
| `python -m gov` | Start gov in this folder |
| `python -m gov path/to/folder` | Keep notebooks in another folder |
| `python -m gov --port 9000` | Use another port. The default is 8899, or the next free one |
| `python -m gov --no-browser` | Print the address without opening the browser |
| `python -m gov --version` | Show the version |

gov needs Python 3.9 or newer and an internet connection for live data. It installs no other packages. Old `.xls` files need one extra: `pip install "gov[xls]"`.

## What you can do in the browser

### Explore

- Pick a continent, country, state or region, and city, from the world map or from lists.
- Filter by source or by 14 categories: Economy, Finance & budget, Population, Health, Education, Environment & climate, Agriculture & food, Energy, Transport, Maps & places, Government & law, Jobs & income, Safety & crime, and Science & technology.
- Search in your own words. gov asks all the sources for that place at the same time.
- Save datasets with the star to find them again.

**Search by words and category**

![Search results for renewable energy in the Energy category](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/search.png)

**Go down to a state and city**

![Datasets for New York City, with the state and city filters](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/city.png)

**Keep a list of saved datasets**

![The Saved page with four education datasets](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/saved.png)

### Open a dataset

- **Table:** sort, search and scroll through long tables, and download them as CSV.
- **Chart:** line, bar, world map, scatter, histogram, box, donut, correlation and missing values. Save any chart as SVG.
- **About:** publisher, licence, last update, files and a link to the original page.
- For worldwide datasets, compare countries side by side or show a whole continent.

gov opens CSV, Excel, JSON and GeoJSON files, also inside ZIP files.

![Population of Brazil, India and the United States as a table](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/table.png)

#### Charts

**World map: life expectancy by country**

![Life expectancy by country on a world map](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/map.png)

Select a chart to see it full size.

| | |
|---|---|
| **Line: GDP per capita**<br>[![GDP per capita of Brazil, China, India and South Africa as a line chart](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart.png)](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart.png) | **Line: solar electricity**<br>[![Solar electricity generation of five countries as a line chart](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-solar.png)](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-solar.png) |
| **Scatter: life expectancy and GDP**<br>[![Life expectancy against GDP per capita as a scatter chart](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-scatter.png)](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-scatter.png) | **Bar: CO2 emissions per person**<br>[![CO2 emissions per person in eight countries as a bar chart](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-bar.png)](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-bar.png) |
| **Donut: share of population**<br>[![Population of seven countries as a donut chart](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-donut.png)](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-donut.png) | **Correlation: electricity sources**<br>[![Correlation between sources of electricity as a heatmap](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-correlation.png)](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-correlation.png) |
| **Box: spread of life expectancy**<br>[![Life expectancy in seven countries as a box chart](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-box.png)](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-box.png) | **Histogram: life expectancy**<br>[![Life expectancy worldwide as a histogram](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-histogram.png)](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/chart-histogram.png) |

### Work in notebooks

- Write code and text cells, and see tables, charts and errors below each cell.
- **Add data** searches for a dataset and writes the Python that loads it. **Open in notebook** does the same from a dataset's page.
- Your work saves by itself in standard `.ipynb` files, which Jupyter and VS Code can open too.

| Key | Action |
|---|---|
| `Shift` + `Enter` | Run the cell and go to the next |
| `Ctrl` + `Enter` | Run the cell |
| `Esc` / `Enter` | Stop / start typing in a cell |
| `A` / `B` | Add a cell above / below |
| `D` `D` | Delete the cell |
| `Z` | Undo delete |
| `M` / `Y` | Change to text / code |

![A notebook that loads life expectancy data and draws a line chart](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/notebook.png)

**Add data** opens beside the notebook:

![The Add data panel open beside a notebook](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/add-data.png)

### Browse portals

See every source gov reads, plus a directory of other open data portals to visit.

![The Portals page with international sources](https://raw.githubusercontent.com/falconinformatics/gov/main/docs/images/portals.png)

### Accounts are optional

You can use everything as a guest. An account only keeps saved datasets apart for people who share a computer, and it stays on that computer.

## How notebooks run

gov has its own small notebook engine, so Jupyter does not need to be installed.

1. The first time you run a cell in a notebook, gov starts a separate Python process for that notebook, in your notebook folder.
2. Your code goes to that process, and its output comes back to the page as it appears.
3. Variables stay in memory between cells until you restart or shut down the notebook, or stop gov.

It uses the same Python that gov is installed in, so any package you install there, such as pandas, can be imported in a notebook. Your code runs on your computer with your own permissions, so only run notebooks you trust. Jupyter's `%` and `!` commands, `input()` and widgets are not supported.

## Use it in Python

### Find and load data

```python
import gov

# Search every source for a place
results = gov.search("literacy", country="India")
print(results)

# Load a dataset by its id
population = gov.load("worldbank:SP.POP.TOTL", country=["India", "Kenya"])
print(population.head())

# Go down to a state or city
gov.states("India")
gov.cities("India", "Telangana")
gov.search("water", country="India", state="Telangana", city="Hyderabad")
```

Every dataset has an id made of its source and its code there, such as `worldbank:SP.POP.TOTL`. Search results and the **About** tab show it.

### Draw charts

```python
chart = gov.chart(population, "line", x="year", y="value", by="country")
chart.save("population.svg")
```

Leave out the chart type or the columns and gov picks sensible ones. The types are `line`, `bar`, `map`, `scatter`, `histogram`, `box`, `donut`, `heatmap` and `missing`. Use `size=(1000, 500)` to set the width and height.

### Analyse

```python
india = population.where("country", "India")

gov.describe(india.column("value"))                                       # count, mean, median, spread
gov.aggregate(population, by="country", value="value", how="max")         # one number per country
print(gov.report(population, ["value"]))                                  # a short text report
gov.percent_change(1_000, 1_250)                                          # 25.0
```

| Task | Functions |
|---|---|
| Find and open | `search`, `load`, `info`, `sources`, `read_csv` |
| Places | `countries`, `states`, `cities` |
| Clean | `to_numeric`, `parse_number`, `drop_missing`, `is_missing` |
| Statistics | `describe`, `frequency`, `distribution`, `percentage`, `ratio`, `percent_change` |
| Compare | `aggregate`, `change_between`, `rank` |
| Indicators | `rate_per`, `per_capita`, `dependency_ratio`, `sex_ratio`, `average_household_size`, `unemployment_rate`, `cagr` |
| Report | `summarize`, `format_summary`, `report` |
| Chart | `chart` |

Tables are `Dataset` objects with `head`, `select`, `filter`, `where`, `column` and `with_column`. Use Python's `help()` for the details, for example `help(gov.load)`.

## Data sources

gov reads 77 sources:

- **International:** World Bank, Our World in Data, World Health Organization, International Monetary Fund, United Nations SDG, UNESCO, International Labour Organization, Eurostat, European Data Portal, Humanitarian Data Exchange, openAFRICA, Inter-American Development Bank and ArcGIS Hub.
- **National, state and city portals** in 35 countries, including India, the United States, the United Kingdom, Canada, France, Germany, Italy, Japan, Brazil, Australia, Pakistan and Qatar.

International sources cover almost every country, so there is data even where a country has no portal in gov yet.

### How gov gets the data

gov comes with a list of about 46,000 indicators from seven international agencies, so those searches are fast. Other sources are searched live. When you open a dataset, gov asks the publisher's API or downloads the published file, turns it into a table on your computer and keeps a copy for a while, so opening it again is quick. Nothing passes through a Falcon Informatics server.

### Good to know

- data.gov.in needs a free API key to open files. Add it from the account menu, or with `gov.set_key("data_gov_in", "...")`.
- Files over 150 MB are not opened. Long tables stop at 300,000 rows, or 50,000 on some portals, and gov tells you when that happens.
- Some portals do not let programs download their files, and any portal can be down. gov says so and links to the original page.
- Each dataset keeps its own licence. Check it before you publish results.

Place names come from [GeoNames](https://www.geonames.org) (CC BY 4.0), the map from [Natural Earth](https://www.naturalearthdata.com) (public domain) and the portal directory from [dataportals.org](https://dataportals.org).

## Privacy and safety

- The server only answers on your own computer, through the private address printed in the terminal.
- Sources receive only what is needed to answer you: search words, a place or a dataset id. Your account, notebooks and saved list are never sent.
- Passwords are stored as salted hashes. API keys are kept in a file on your computer and sent only to the portal they belong to.
- Accounts, keys and downloaded copies are in your user data folder. Set `GOV_HOME` to use another folder.
- Found a security problem? Email [info@falconinformatics.com](mailto:info@falconinformatics.com) instead of opening a public issue.

## Who it is for

- **Researchers and students** who need public figures with a clear source.
- **Data analysts and journalists** who compare places, years and subjects.
- **Developers** who want government data in scripts, reports and data pipelines.

## Develop

```
git clone https://github.com/falconinformatics/gov.git
cd gov
pip install -e ".[dev]"
pytest
```

| Script | What it does |
|---|---|
| `python tools/dev_server.py` | Runs gov with throwaway settings |
| `python tools/check_sources.py` | Asks every live source for data |
| `python tools/build_data.py` | Rebuilds the bundled places, map and indicators |

## Project

Project: gov  
Website: [falconinformatics.com](https://falconinformatics.com)  
Developer: [Falcon Informatics](mailto:info@falconinformatics.com)  
Programming Language: Python 3.9 or newer  
License: [GPL-3.0-only](https://github.com/falconinformatics/gov/blob/main/LICENSE)  
Distribution: Python Package Index (PyPI)  
Category: Open Government Data and Statistical Analysis

gov is an independent software project and is not affiliated with, endorsed by, or officially connected to any government authority.

## Licence

gov is free software released under the [GNU General Public License v3.0 (GPL-3.0-only)](https://github.com/falconinformatics/gov/blob/main/LICENSE). The licence text is also installed with the package.

The data you open with gov is not covered by this licence. Each dataset keeps its publisher's own licence.

## Credits

Author: Zabiullah Khan, Insiya Maryam, Juveria Talha, Syeda Zoya, Raju Kumar Allam, Sasi Kumar A

Maintainer: [Falcon Informatics](mailto:info@falconinformatics.com)
