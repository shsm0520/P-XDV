import csv
import io
import ipaddress
import json
import os
import re
import subprocess
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from urllib.error import HTTPError, URLError

import psycopg
from psycopg import sql
from fastapi import FastAPI, HTTPException, Body
from pydantic import BaseModel, Field
from typing import Any, Literal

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
    rf"select\s+(\*|{field}(?:\s*,\s*{field})*)\s+from\s+({name})(?:\s+(?:as\s+)?({name}))?"
    rf"(?:\s+(?:(?:full|left|right)(?:\s+outer)?\s+|inner\s+)?join\s+({name})"
    rf"(?:\s+(?:as\s+)?({name}))?\s+on\s*\(?\s*{equal}(?:\s+and\s+{equal})*\s*\)?)?", re.I | re.ASCII)

POSTED_PRICE_COLS = {"price", "base_price", "posted_price", "ps", "p_s", "b_price"}
SAFE_METRIC_COLS = {
    "total_ig", "total_price", "p_s", "p", "imp", "cov", "info", "hm",
    "match_count", "avg_p", "global_avg_p", "price_ratio", "relative_pct",
    "discount_pct", "explanation", "total_prov_all", "pattern_ig",
    "coverage", "informativeness", "fscoretopk",
}


def is_seller_table(table: str | None) -> bool:
    return bool(table) and (table == "shared" or table.endswith("_shared"))


def is_safe_metric(col: str) -> bool:
    low = col.lower()
    return low in SAFE_METRIC_COLS or low in POSTED_PRICE_COLS or low.startswith(("ig_", "price_"))


def select_origins(select_clause, left_table, left_alias, right_table, right_alias, known):
    if select_clause.strip() == "*":
        origins = [("seller" if is_seller_table(left_table) else "buyer")] * len(known[left_table])
        if right_table:
            origins += [("seller" if is_seller_table(right_table) else "buyer")] * len(known[right_table])
        return origins
    left_cols = {c[0].lower() for c in known[left_table]}
    right_cols = {c[0].lower() for c in known[right_table]} if right_table else set()
    origins = []
    for item in (part.strip() for part in select_clause.split(",")):
        if "." in item:
            alias, _ = item.split(".", 1)
            a = alias.strip().lower()
            if right_table and a == right_alias:
                origins.append("seller" if is_seller_table(right_table) else "buyer")
            else:
                origins.append("seller" if is_seller_table(left_table) else "buyer")
        else:
            col = item.lower()
            in_left, in_right = col in left_cols, col in right_cols
            if in_left and not in_right:
                origins.append("seller" if is_seller_table(left_table) else "buyer")
            elif in_right and not in_left:
                origins.append("seller" if is_seller_table(right_table) else "buyer")
            else:
                origins.append("seller" if (is_seller_table(left_table) or is_seller_table(right_table)) else "buyer")
    return origins


def sanitize_explanation_text(text: str, left_is_seller: bool) -> str:
    text = re.sub(r"The sharers [A-Za-z0-9_]+ value is [^.]+\.\s*", "", text)
    if left_is_seller:
        text = re.sub(r"The owners [A-Za-z0-9_]+ value is [^.]+\.\s*", "", text)
    text = re.sub(
        r"(The integrated output [A-Za-z0-9_]+ changed from the owners value [^.]+?) to [^.]+(\.)",
        r"\1\2",
        text,
    )
    text = re.sub(r"The integrated output [A-Za-z0-9_]+ is [^.]+\.\s*", "", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def filter_seller_data(mode, columns, rows, col_table_oids, seller_oids, left_table, right_table, q_origins):
    left_seller = is_seller_table(left_table)
    right_seller = is_seller_table(right_table)
    if not (left_seller or right_seller):
        return list(columns), [list(r) for r in rows], []

    drop_idx = set()
    if mode == "query":
        for i, col in enumerate(columns):
            if col.lower() in POSTED_PRICE_COLS:
                continue
            oid = col_table_oids[i] if i < len(col_table_oids) else 0
            if oid in seller_oids or (oid == 0 and i < len(q_origins) and q_origins[i] == "seller"):
                drop_idx.add(i)
    else:
        for i, col in enumerate(columns):
            low = col.lower()
            if is_safe_metric(low):
                continue
            stripped = low.removeprefix("index_").removeprefix("i_")
            if low.startswith(("provw_", "prov_w_")):
                drop_idx.add(i)
            elif stripped.startswith("a_"):
                if left_seller:
                    drop_idx.add(i)
            elif stripped.startswith("b_"):
                if right_seller:
                    drop_idx.add(i)
            else:
                # Drop integrated Q-output columns so seller values and seller-only rows are never exposed.
                drop_idx.add(i)

    buyer_prefix = "b_" if left_seller and not right_seller else "a_"
    buyer_attr_indices = {}
    for i, col in enumerate(columns):
        stripped = col.lower().removeprefix("index_").removeprefix("i_")
        if stripped.startswith(buyer_prefix):
            buyer_attr_indices[stripped[len(buyer_prefix):]] = i

    keep_idx = [i for i in range(len(columns)) if i not in drop_idx]
    kept_columns = [columns[i] for i in keep_idx]
    hidden_columns = [columns[i] for i in sorted(drop_idx)]

    expl_idx = next((i for i, c in enumerate(columns) if c.lower() == "explanation"), None)
    clean_rows = []
    for row in rows:
        out_row = []
        for i in keep_idx:
            val = row[i]
            if mode == "explain" and i == expl_idx and isinstance(val, str):
                val = sanitize_explanation_text(val, left_seller)
                for attr_name, b_idx in buyer_attr_indices.items():
                    if row[b_idx] is None:
                        val = re.sub(
                            rf"The join attribute {re.escape(attr_name)} is [^.]+\.\s*",
                            "",
                            val,
                        )
                val = re.sub(r"\s{2,}", " ", val).strip()
            out_row.append(val)
        clean_rows.append(out_row)
    return kept_columns, clean_rows, hidden_columns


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


BLOCKED_PROXY_HOSTS = {
    "localhost", "localhost.localdomain", "db", "worker", "backend", "frontend",
    "metadata.google.internal", "metadata",
}
LLM_PROXY_MAX_BYTES = 2_000_000


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "Redirects are disabled for LLM proxy.", headers, fp)


_llm_opener = build_opener(_NoRedirect)


def _validate_llm_url(raw_url: str) -> str:
    url = (raw_url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(400, "Invalid LLM endpoint URL.")
    host = parsed.hostname.lower().strip(".")
    if host in BLOCKED_PROXY_HOSTS:
        raise HTTPException(400, f"Host '{host}' cannot be accessed through the P-XDV server proxy.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast:
            raise HTTPException(400, f"IP '{host}' is blocked by the P-XDV server proxy.")
    except ValueError:
        pass
    return url


def _extract_upstream_error(raw: bytes, fallback: str) -> str:
    try:
        data = json.loads(raw.decode("utf-8", errors="replace"))
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"])
            if isinstance(err, str) and err:
                return err
            if data.get("detail"):
                return str(data["detail"])
    except Exception:
        pass
    return fallback


class LlmModelsReq(BaseModel):
    candidates: list[str] = Field(min_length=1, max_length=8)
    token: str = ""


class LlmChatReq(BaseModel):
    endpoint: str
    payload: dict[str, Any]
    token: str = ""
    provider: str = "local"


@app.post("/llm/models")
def proxy_llm_models(body: LlmModelsReq):
    headers = {"Accept": "application/json"}
    token = body.token.strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    last_error = "No compatible models endpoint found."
    for raw_url in body.candidates:
        url = _validate_llm_url(raw_url)
        req = Request(url, headers=headers, method="GET")
        try:
            with _llm_opener.open(req, timeout=6) as res:
                raw = res.read(LLM_PROXY_MAX_BYTES)
                data = json.loads(raw.decode("utf-8", errors="replace"))
                if isinstance(data, dict) and data.get("error"):
                    last_error = _extract_upstream_error(raw, "Endpoint returned an error payload.")
                    continue
                items = (
                    data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), list)
                    else data.get("models") if isinstance(data, dict) and isinstance(data.get("models"), list)
                    else data if isinstance(data, list)
                    else None
                )
                if items:
                    return {"url": url, "path": urlparse(url).path, "payload": data}
                last_error = f"Empty model list from {urlparse(url).path}"
        except HTTPError as e:
            err_body = e.read(65536)
            msg = _extract_upstream_error(err_body, f"HTTP {e.code} from {urlparse(url).path}")
            if e.code in (401, 403):
                raise HTTPException(e.code, msg)
            last_error = msg
        except (URLError, TimeoutError, OSError) as e:
            reason = getattr(e, "reason", str(e))
            raise HTTPException(502, f"P-XDV server cannot reach {url}: {reason}")
        except (ValueError, UnicodeDecodeError):
            last_error = f"Non-JSON response from {urlparse(url).path}"

    raise HTTPException(502, last_error)


@app.post("/llm/chat")
def proxy_llm_chat(body: LlmChatReq):
    url = _validate_llm_url(body.endpoint)
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    token = body.token.strip()
    if token:
        if body.provider == "anthropic":
            headers["x-api-key"] = token
            headers["anthropic-version"] = "2023-06-01"
        else:
            headers["Authorization"] = f"Bearer {token}"

    encoded = json.dumps(body.payload).encode("utf-8")
    req = Request(url, data=encoded, headers=headers, method="POST")
    try:
        with _llm_opener.open(req, timeout=60) as res:
            raw = res.read(LLM_PROXY_MAX_BYTES)
            return json.loads(raw.decode("utf-8", errors="replace"))
    except HTTPError as e:
        err_body = e.read(65536)
        msg = _extract_upstream_error(err_body, f"Upstream LLM HTTP {e.code}")
        raise HTTPException(e.code if 400 <= e.code < 600 else 502, msg)
    except (URLError, TimeoutError, OSError) as e:
        reason = getattr(e, "reason", str(e))
        raise HTTPException(502, f"P-XDV server cannot reach {url}: {reason}")
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(502, "Upstream LLM returned invalid JSON.")


@worker.post("/run")
def run(job: Job):
    query = job.query.strip().removesuffix(";").strip()
    match = grammar.fullmatch(query)
    if not match or (job.mode != "query" and not match[4]):
        raise HTTPException(400, "Use a simple SELECT with one equality JOIN for valuation. See the AQI example.")
    select_clause, left_table, left_alias, right_table, right_alias = match.groups()
    left_table = left_table.lower()
    left_alias = (left_alias or left_table).lower()
    right_table = right_table.lower() if right_table else None
    right_alias = (right_alias or right_table).lower() if right_table else None
    with psycopg.connect() as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL statement_timeout = '25s'")
        known = schemas(db)
        if any(t and t not in known for t in (left_table, right_table)):
            raise HTTPException(400, "Unknown table. Refresh schemas.")
        q_origins = select_origins(select_clause, left_table, left_alias, right_table, right_alias, known)
        seller_tables = [t for t in (left_table, right_table) if is_seller_table(t)]
        seller_oids = set()
        if job.mode == "query" and seller_tables:
            seller_oids = {
                r[0] for r in db.execute(
                    "SELECT oid FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relname::text = ANY(%s)",
                    (seller_tables,),
                )
            }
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
                columns = [c.name for c in cur.description]
                pgres = cur.pgresult
                col_table_oids = [
                    (pgres.ftable(i) or 0) if pgres is not None else 0
                    for i in range(len(columns))
                ]
                kept_columns, clean_rows, hidden_cols = filter_seller_data(
                    job.mode, columns, rows[:100], col_table_oids,
                    seller_oids, left_table, right_table, q_origins,
                )
                if job.mode == "query" and not kept_columns and hidden_cols:
                    raise HTTPException(
                        400,
                        "Raw seller tables cannot be previewed directly. Join with an owned table or run valuation.",
                    )
                return {"columns": kept_columns, "rows": clean_rows, "hidden_columns": hidden_cols,
                        "truncated": len(rows) > 100, "warning": warning}
        except psycopg.Error as e:
            raise HTTPException(400, e.diag.message_primary or "Query failed.")
