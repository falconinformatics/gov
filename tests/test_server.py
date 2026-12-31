"""The local server, driven over real HTTP. Nothing here uses the internet."""

import http.client
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from gov.cli import main
from gov.catalog import OpenDataset
from gov.notebook.files import NotebookError, NotebookFolder
from gov.server import GovServer, api
from gov.sources import get_source
from gov.store import AccountError, Store


class Client:
    def __init__(self, server):
        self.server, self.cookies = server, {}

    def ask(self, method, path, data=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=30)
        base = {"Host": f"localhost:{self.server.port}", "Cookie": "; ".join(f"{k}={v}" for k, v in self.cookies.items())}
        if method == "POST":
            base.update({"Origin": f"http://localhost:{self.server.port}", "Content-Type": "application/json"})
        base.update({k.replace("_", "-"): v for k, v in headers.items()})
        connection.request(method, path, json.dumps(data or {}) if method == "POST" else None, base)
        response = connection.getresponse()
        body = response.read()
        for cookie in response.headers.get_all("Set-Cookie") or []:
            name, value = cookie.split(";")[0].split("=", 1)
            self.cookies[name] = value
        connection.close()
        return response, body

    def get(self, path):
        response, body = self.ask("GET", f"/api/{path}")
        return response.status, json.loads(body)

    def post(self, path, **data):
        response, body = self.ask("POST", f"/api/{path}", data)
        return response.status, json.loads(body)

    def run(self, name, code):
        _, body = self.ask("POST", "/api/kernel/run", {"name": name, "code": code})
        return [json.loads(line) for line in body.splitlines()]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GOV_HOME", str(home))
        server = GovServer(0, tmp_path_factory.mktemp("books"), token="secret")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        yield server
        server.shutdown()
        server.close()


@pytest.fixture
def client(server):
    client = Client(server)
    assert client.ask("GET", "/?token=secret")[0].status == 303
    return client


class TestAccess:
    def test_locked_without_token(self, server):
        stranger = Client(server)
        assert stranger.ask("GET", "/")[0].status == 401
        assert stranger.ask("GET", "/?token=wrong")[0].status == 401
        assert stranger.get("start")[0] == 401
        assert stranger.ask("POST", "/api/kernel/run", {"name": "a", "code": "1"})[0].status == 401

    def test_token_cookie_is_private(self, server):
        response, _ = Client(server).ask("GET", "/?token=secret")
        cookie = response.headers["Set-Cookie"]
        assert "HttpOnly" in cookie and "SameSite=Strict" in cookie and response.headers["Location"] == "/"

    def test_other_host_names_are_refused(self, client):
        assert client.ask("GET", "/", Host="evil.example:80")[0].status == 403

    @pytest.mark.parametrize("headers", [{"Origin": "http://evil.example"}, {"Content_Type": "text/plain"}])
    def test_posts_from_other_sites_are_refused(self, client, headers):
        assert client.ask("POST", "/api/notebooks/create", {}, **headers)[0].status == 403

    @pytest.mark.parametrize("path", ["/../app.py", "/js/../../app.py", "/..%2fapp.py", "/js//main.js", "/C:/Windows/win.ini", "/nothing.js"])
    def test_only_page_files_are_served(self, client, path):
        assert client.ask("GET", path)[0].status == 404

    def test_page_and_its_files(self, client):
        response, body = client.ask("GET", "/")
        assert response.status == 200 and b"/js/main.js" in body
        assert "script-src 'self'" in response.headers["Content-Security-Policy"]
        for path in ("/app.css", "/js/main.js", "/js/notebook.js", "/fonts/inter-latin.woff2", "/img/falcon.png", "/img/gov.svg", "/world.json"):
            assert client.ask("GET", path)[0].status == 200


class TestData:
    def test_start(self, client):
        status, data = client.get("start")
        assert status == 200 and data["user"] is None and len(data["countries"]) > 240 and data["categories"] and data["charts"]

    def test_search(self, client):
        status, data = client.get("search?source=worldbank&q=population&limit=5")
        assert status == 200 and data["items"][0]["title"] == "Population, total" and len(data["items"]) == 5

    def test_regions(self, client):
        assert "Telangana" in client.get("regions?country=IND")[1]["states"]
        assert "Hyderabad" in client.get("regions?country=IND&state=Telangana")[1]["cities"]

    def test_plain_errors(self, client):
        assert client.get("regions?country=Atlantis")[0] == 400
        assert client.get("nothing")[0] == 404

    def test_missing_field_is_a_plain_error(self, client):
        status, data = client.get("search")
        assert status == 400 and "source" in data["error"]

    def test_table_sort_find_chart_export(self, client, monkeypatch):
        info = get_source("worldbank").info("SP.POP.TOTL")
        rows = [("India", "IND", 2000, 10), ("India", "IND", 2001, None), ("Japan", "JPN", 2000, 30), ("=cmd()", "JPN", 2001, 20)]
        monkeypatch.setattr(api.catalog, "load", lambda *a, **k: OpenDataset(["country", "code", "year", "value"], rows, info, 4))
        base = "table?id=worldbank:SP.POP.TOTL&countries=TEST"
        first = client.get(base + "&first=1")[1]
        assert [c["kind"] for c in first["columns"]] == ["text", "text", "time", "number"] and first["matching"] == 4
        assert [r[3] for r in client.get(base + "&sort=value&descending=1")[1]["rows"]] == [30, 20, 10, None]
        assert client.get(base + "&find=japan")[1]["matching"] == 1
        assert client.get("chart?id=worldbank:SP.POP.TOTL&countries=TEST&kind=line")[1]["svg"].startswith("<svg")
        response, body = client.ask("GET", "/api/export?id=worldbank:SP.POP.TOTL&countries=TEST")
        assert "attachment" in response.headers["Content-Disposition"] and "'=cmd()" in body.decode("utf-8-sig")


class TestNotebooks:
    def test_whole_life_of_a_notebook(self, client, server):
        name = client.post("notebooks/create", name="My work")[1]["name"]
        cells = [{"cell_type": "markdown", "source": "# Title\ntext"}, {"cell_type": "code", "source": "1 + 1", "outputs": [], "execution_count": None}]
        assert client.post("notebook/save", name=name, cells=cells)[0] == 200
        on_disk = json.loads((server.folder.folder / name).read_text("utf-8"))
        assert on_disk["nbformat"] == 4 and on_disk["cells"][0]["source"] == ["# Title\n", "text"]
        assert client.get(f"notebook?name={name.replace(' ', '%20')}")[1]["cells"][0]["source"] == "# Title\ntext"
        renamed = client.post("notebook/rename", name=name, to="Other")[1]["name"]
        assert renamed == "Other.ipynb"
        assert client.post("notebook/delete", name=renamed)[0] == 200
        assert list((server.folder.folder / ".gov-trash").glob("Other*.ipynb"))
        assert client.get("notebook?name=Other.ipynb")[0] == 400

    @pytest.mark.parametrize("name", ["../out", "a/b", "a\\b", "C:x", "con", "", "..", "x" * 200])
    def test_names_stay_inside_the_folder(self, tmp_path, name):
        with pytest.raises(NotebookError):
            NotebookFolder(tmp_path).create(name)

    def test_running_code(self, client):
        client.post("notebooks/create", name="Run")
        messages = client.run("Run.ipynb", "x = 20\nprint('hi')\nx + 1")
        assert messages[0]["text"].strip() == "hi"
        assert next(m for m in messages if m["type"] == "result")["data"]["text/plain"] == "21"
        assert messages[-1]["ok"] is True
        assert client.run("Run.ipynb", "x")[0]["data"]["text/plain"] == "20"
        failed = client.run("Run.ipynb", "x = (")
        assert failed[0]["ename"] == "SyntaxError" and "worker.py" not in "".join(failed[0]["traceback"]) and failed[-1]["ok"] is False
        assert client.post("kernel/restart", name="Run.ipynb")[0] == 200
        assert client.run("Run.ipynb", "x")[0]["ename"] == "NameError"
        assert next(n for n in client.get("notebooks")[1] if n["name"] == "Run.ipynb")["running"]
        client.post("kernel/stop", name="Run.ipynb")

    def test_interrupt(self, client):
        client.run("Stop.ipynb", "1")
        timer = threading.Timer(1, lambda: client.post("kernel/interrupt", name="Stop.ipynb"))
        timer.start()
        messages = client.run("Stop.ipynb", "import time\nwhile True: time.sleep(0.05)")
        assert messages[0]["ename"] == "Stopped"
        assert client.run("Stop.ipynb", "2")[0]["data"]["text/plain"] == "2"
        client.post("kernel/stop", name="Stop.ipynb")


class TestAccounts:
    def test_sign_up_in_and_out(self, client):
        assert client.post("account/create", name="Ravi", password="short")[0] == 400
        assert client.post("account/create", name="Asha", password="correct horse")[1]["user"] == "Asha"
        assert client.get("start")[1]["user"] == "Asha"
        assert client.post("saved/add", id="worldbank:SP.POP.TOTL")[1][0]["title"] == "Population, total"
        assert client.post("account/leave")[1] == {"user": None, "saved": []}
        assert client.get("start")[1]["user"] is None
        assert client.post("account/enter", name="Asha", password="wrong")[0] == 400
        assert len(client.post("account/enter", name="asha", password="correct horse")[1]["saved"]) == 1
        assert client.post("saved/remove", id="worldbank:SP.POP.TOTL")[1] == []

    def test_passwords_are_never_stored(self, tmp_path):
        store = Store(tmp_path / "a.sqlite")
        token = store.sign_up("Asha", "correct horse")
        body = (tmp_path / "a.sqlite").read_bytes()
        assert b"correct horse" not in body and token.encode() not in body
        with pytest.raises(AccountError):
            store.sign_up("ASHA", "another password")


class TestCommand:
    def test_version(self, capsys):
        with pytest.raises(SystemExit) as stopped:
            main(["--version"])
        assert stopped.value.code == 0 and capsys.readouterr().out.startswith("gov ")

    def test_python_m_gov_is_the_only_way_to_start(self):
        root = Path(__file__).parents[1]
        shown = subprocess.run([sys.executable, "-m", "gov", "--help"], capture_output=True, text=True, timeout=60, env={**os.environ, "PYTHONPATH": str(root / "src")})
        assert shown.returncode == 0 and shown.stdout.startswith("usage: python -m gov")
        assert "[project.scripts]" not in (root / "pyproject.toml").read_text(encoding="utf-8")

    def test_missing_folder(self, capsys):
        assert main(["no-such-folder", "--no-browser"]) == 1
        assert "no-such-folder" in capsys.readouterr().err
