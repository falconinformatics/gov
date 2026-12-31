import io
import json
import zipfile
from xml.dom import minidom

import pytest

import gov
from gov import Dataset, net
from gov.charts import KINDS
from gov.tables import read_table

FIGURES = Dataset(["country", "code", "year", "value", "gdp"], [
    (name, code, year, base + year - 2000, base * 2.5 + (year - 2000) ** 2 if year != 2005 else None)
    for name, code, base in (("India", "IND", 100), ("Japan", "JPN", 50), ("Kenya", "KEN", 20)) for year in range(2000, 2010)])


def zipped(**files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, body in files.items():
            archive.writestr(name.replace("__", "/").replace("_dot_", "."), body)
    return out.getvalue()


class TestTables:
    def test_csv(self):
        table = read_table("name;count\nÅbo;1,5\nX;\n".encode("latin-1"))
        assert table.columns == ["name", "count"] and table.rows[0][0] == "Åbo" and table.rows[1][1] is None

    def test_codes_keep_leading_zeros(self):
        assert read_table(b"code,n\n007,1\n010,2\n").rows[0][0] == "007"

    def test_json_records(self):
        table = read_table(json.dumps({"result": {"records": [{"a": 1, "b": "x"}, {"a": 2}]}}).encode())
        assert table.columns == ["a", "b"] and len(table.rows) == 2

    def test_xlsx(self):
        ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
        body = zipped(**{
            "xl__workbook_dot_xml": f'<workbook {ns} {rel}><sheets><sheet name="A" sheetId="1" r:id="rId1"/></sheets></workbook>',
            "xl___rels__workbook_dot_xml_dot_rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="w" Target="worksheets/sheet1.xml"/></Relationships>',
            "xl__worksheets__sheet1_dot_xml": f'<worksheet {ns}><sheetData><row><c r="A1" t="inlineStr"><is><t>city</t></is></c><c r="B1" t="inlineStr"><is><t>n</t></is></c></row>'
                                              '<row><c r="A2" t="inlineStr"><is><t>Pune</t></is></c><c r="B2"><v>7</v></c></row></sheetData></worksheet>'})
        table = read_table(body)
        assert table.columns == ["city", "n"] and list(table.rows[0]) == ["Pune", 7]

    def test_web_page_is_refused(self):
        with pytest.raises(gov.GovError):
            read_table(b"<!DOCTYPE html><html><body>Sign in</body></html>")


class TestCharts:
    @pytest.mark.parametrize("kind", list(KINDS))
    def test_every_kind_draws_valid_svg(self, kind):
        made = gov.chart(FIGURES, kind)
        assert made.kind == kind
        minidom.parseString(made.svg)
        assert "nan" not in made.svg.lower().replace("finance", "")

    @pytest.mark.parametrize("kind", list(KINDS))
    def test_a_chart_takes_the_size_it_is_given(self, kind):
        for width, height in ((340, 300), (1200, 340)):
            drawn = minidom.parseString(gov.chart(FIGURES, kind, size=(width, height)).svg).documentElement
            assert drawn.getAttribute("viewBox").split()[2] == str(760 if kind == "donut" else width)
        assert 'viewBox="0 0 760 ' in gov.chart(FIGURES, kind).svg

    def test_a_silly_size_is_refused(self):
        with pytest.raises(ValueError, match="width and a height"):
            gov.chart(FIGURES, "bar", size=(10, 10))

    def test_scatter_never_plots_a_column_against_itself(self):
        one = Dataset(["country", "code", "year", "value"], [("India", "IND", 2000 + i, i) for i in range(5)])
        assert "value against year" in gov.chart(one, "scatter").svg

    def test_names_are_escaped(self):
        data = Dataset(["who", "n"], [("<script>alert(1)</script>", 1), ("b & c", 2)])
        assert "<script" not in gov.chart(data, "bar", x="who", y="n").svg

    def test_plain_errors(self):
        with pytest.raises((gov.GovError, ValueError), match="nope"):
            gov.chart(FIGURES, "line", y="nope")
        with pytest.raises((gov.GovError, ValueError)):
            gov.chart(FIGURES, "pie3d")

    def test_one_row_and_no_rows(self):
        gov.chart(Dataset(["year", "value"], [(2020, 5)]), "line")
        with pytest.raises((gov.GovError, ValueError)):
            gov.chart(Dataset(["year", "value"], []), "line")


@pytest.mark.parametrize("url", ["http://127.0.0.1/x", "http://localhost:80/", "http://169.254.169.254/latest", "file:///etc/passwd", "http://[::1]/"])
def test_downloads_never_reach_this_computer(url):
    with pytest.raises(gov.GovError):
        net.get(url, cache=0)
