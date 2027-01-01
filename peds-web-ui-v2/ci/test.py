"""Run inside the isolated CI backend through the actual nginx proxy."""
import json
from urllib.request import Request, urlopen


def request(path, payload=None):
    body = json.dumps(payload).encode() if payload else None
    req = Request("http://frontend" + path, body, {"Content-Type": "application/json"})
    with urlopen(req, timeout=70) as response:
        return response.read()


versions = json.loads(request("/versions.json"))
assert versions["versions"] and versions["latest"] in versions["versions"]
root_html = request("/")
assert b"<html" in root_html.lower()
assert root_html == request(f"/{versions['latest']}/")
for version in versions["versions"]:
    assert b"<html" in request(f"/{version}/").lower()
    assert b"<html" in request(f"/{version}").lower()
assert {"owned", "shared"} <= json.loads(request("/api/schemas")).keys()
query = "SELECT * FROM owned o FULL OUTER JOIN shared s ON (o.county = s.county AND o.year = s.year)"
for mode, count in (("query", 5), ("price", 5), ("explain", 10)):
    result = json.loads(request("/api/run", {"mode": mode, "query": query, "k": 10}))
    rows = result["rows"]
    columns = [name.lower() for name in result["columns"]]
    hidden = result.get("hidden_columns", [])
    assert len(rows) == count and not result["truncated"], mode
    assert hidden, f"Expected seller columns to be hidden in {mode}"
    assert "gdays" not in columns and not any(c.startswith(("b_", "provw_", "prov_w_")) for c in columns), (mode, columns)
    assert all("[REDACTED]" not in str(cell) for row in rows for cell in row), mode
    if mode == "price":
        assert sum(float(row[columns.index("total_price")]) for row in rows) == 425
        assert sum(int(row[columns.index("total_ig")]) for row in rows) == 59
    print(mode, count, "hidden:", len(hidden), "engine diagnostic:", result["warning"])

