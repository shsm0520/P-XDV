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
    redacted = result.get("redacted_columns", [])
    assert len(rows) == count and not result["truncated"], mode
    assert redacted, f"Expected seller columns to be redacted in {mode}"
    for row in rows:
        for idx in redacted:
            assert row[idx] == "[REDACTED]" or (mode == "explain" and row[idx] == "*"), (mode, idx, row[idx])
    if mode == "price":
        columns = [name.lower() for name in result["columns"]]
        assert sum(float(row[columns.index("total_price")]) for row in rows) == 425
        assert sum(int(row[columns.index("total_ig")]) for row in rows) == 59
    print(mode, count, "redacted:", len(redacted), "engine diagnostic:", result["warning"])

