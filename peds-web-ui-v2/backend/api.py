import csv
import io
import json
import os
import re
import subprocess
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

import psycopg
from psycopg import sql
from fastapi import FastAPI, HTTPException, Body
from pydantic import BaseModel, Field
from typing import Literal

app = FastAPI()
worker = FastAPI()


@app.get("/healthz")
@worker.get("/healthz")
def health():
    if os.path.isdir("/opt/gprom") and not os.access("/opt/gprom/bin/gprom", os.X_OK):
        raise HTTPException(503, "Missing engine")
    with psycopg.connect(connect_timeout=2) as db:
        db.execute("SELECT 1 FROM owned, shared LIMIT 0")
    return {"status": "ok"}


name = r"[a-z][a-z0-9_]{0,47}"
field = rf"(?:{name}\.)?{name}"
equal = rf"{field}\s*=\s*{field}"
grammar = re.compile(
    rf"select\s+(?:\*|{field}(?:\s*,\s*{field})*)\s+from\s+({name})(?:\s+(?:as\s+)?{name})?"
    rf"(?:\s+(?:(?:full|left|right)(?:\s+outer)?\s+|inner\s+)?join\s+({name})"
    rf"(?:\s+(?:as\s+)?{name})?\s+on\s*\(?\s*{equal}(?:\s+and\s+{equal})*\s*\)?)?", re.I | re.ASCII)


class Job(BaseModel):
    query: str = Field(max_length=2000)
    mode: Literal["query", "price", "explain"]
    k: int = Field(default=10, ge=1, le=50)


def schemas(db):
    rows = db.execute("""SELECT table_name,column_name,data_type FROM information_schema.columns
        WHERE table_schema='public' ORDER BY table_name, ordinal_position""")
    result = {}
    for table, column, kind in rows:
        if table in ("owned", "shared") or table.endswith(("_owned", "_shared")):
            result.setdefault(table, []).append([column, kind])
    return result


@app.get("/schemas")
def tables():
    with psycopg.connect() as db:
        return schemas(db)


@app.post("/upload/{side}/{table}")
def upload(side: Literal["owned", "shared"], table: str, data: bytes = Body(media_type="text/csv")):
    if not re.fullmatch(name, table) or len(data) > 5_000_000:
        raise HTTPException(400, "Use a lowercase table name and a CSV up to 5 MB.")
    table = table if table.endswith("_"+side) else table+"_"+side
    try:
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig")), strict=True)
        columns = [s.strip().lower() for s in next(reader)]
        if not 1 <= len(columns) <= 24 or len(set(columns)) != len(columns) or not all(
                re.fullmatch(name, c) for c in columns):
            raise ValueError()
        rows = []
        for row in reader:
            if len(row) != len(columns) or len(rows) >= 10000:
                raise ValueError()
            rows.append([x or None for x in row])
        if not rows:
            raise ValueError()
    except (ValueError, StopIteration, csv.Error):
        raise HTTPException(400, "Check UTF-8 CSV, unique identifier headers, 1–24 columns and 1–10000 rows.")
    defs = []
    for col, vals in zip(columns, zip(*rows)):
        integer = all(v is None or (re.fullmatch(r"-?(0|[1-9][0-9]{0,8})", v)) for v in vals)
        defs.append(sql.SQL("{} {}").format(sql.Identifier(col), sql.SQL("integer" if integer else "varchar")))
    try:
        with psycopg.connect() as db:
            db.execute(sql.SQL("CREATE TABLE {} ({})").format(sql.Identifier(table), sql.SQL(",").join(defs)))
            with db.cursor().copy(sql.SQL("COPY {} FROM STDIN").format(sql.Identifier(table))) as cp:
                for row in rows:
                    cp.write_row(row)
    except psycopg.errors.DuplicateTable:
        raise HTTPException(409, "Table already exists. Choose a new name.")
    return {"table": table, "rows": len(rows)}


@app.post("/run")
def proxy(job: Job):
    req = Request("http://worker:8000/run", job.model_dump_json().encode(), {"Content-Type":"application/json"})
    try:
        with urlopen(req, timeout=65) as response:
            return json.load(response)
    except HTTPError as e:
        raise HTTPException(e.code, json.loads(e.read()).get("detail") if e.code == 400 else "Worker busy or unavailable.")
    except (URLError, TimeoutError):
        raise HTTPException(503, "Worker unavailable or timed out.")


@worker.post("/run")
def run(job: Job):
    query = job.query.strip().removesuffix(";").strip()
    match = grammar.fullmatch(query)
    if not match or (job.mode != "query" and not match[2]):
        raise HTTPException(400, "Use a simple SELECT with one equality JOIN for valuation. See the AQI example.")
    with psycopg.connect() as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL statement_timeout = '25s'")
        known = schemas(db)
        if any(t and t.lower() not in known for t in match.groups()):
            raise HTTPException(400, "Unknown table. Refresh schemas.")
        warning = False
        if job.mode != "query":
            prefix = "IG" if job.mode == "price" else f"IGEXPL TOP {job.k}"
            try:
                proc = subprocess.run(["/opt/gprom/bin/gprom","-backend","postgres","-host","db",
                    "-port","5432","-db","aqi","-user","pxdv","-passwd",os.environ["PGPASSWORD"],
                    "-treeify-algebra-graphs","-Pexecutor","sql","-sql",f"{prefix} OF ({query});"],
                    capture_output=True, text=True, timeout=25)
            except subprocess.TimeoutExpired:
                raise HTTPException(400, "Engine timed out.")
            output = re.sub(r"\x1b\[[0-9;]*m", "", proc.stdout)
            start = re.search(r"(?m)^(?:WITH |SELECT )", output)
            if proc.returncode or not start:
                raise HTTPException(400, "Engine could not rewrite this JOIN.")
            warning = "ERROR" in output[:start.start()] or "ERROR" in proc.stderr
            query = output[start.start():].strip().removesuffix(";")
        try:
            with db.cursor(name="preview") as cur:
                cur.execute(query)
                rows = cur.fetchmany(101)
                return {"columns":[c.name for c in cur.description], "rows":rows[:100],
                        "truncated":len(rows)>100, "warning":warning}
        except psycopg.Error as e:
            raise HTTPException(400, e.diag.message_primary or "Query failed.")
