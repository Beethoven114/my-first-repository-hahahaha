#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
research-db-query — deterministic, read-only SQLite schema discovery + query runner.

A reference implementation of the rules in SKILL.md. Before writing any SQL you
must know the schema (field definitions, join keys, filter conditions) — otherwise
a missing join condition silently inflates row counts, or a coded field is summed
as a number. This script therefore:
  1. opens the DB READ-ONLY (never mutates the authorized snapshot);
  2. dumps schema.json: tables, columns (name/type/pk), row counts, foreign keys,
     and suggested join keys (shared column names across tables);
  3. runs each query, captures columns + row count, writes results to CSV;
  4. records every query (SQL + status + row count) in query_log.json and every
     failure in failed_queries.json — so a failed query is reported, not masked.

Usage:
  python query_db.py --db data.db [--query "SELECT ..."] [--queries queries.json] [--out out_dir]

  queries.json format (optional): a list of {"id": "...", "sql": "..."} objects.

Outputs (all UTF-8, all text):
  schema.json          tables / columns / row counts / foreign keys / join keys
  query_log.json       per-query: SQL, status, columns, rows, artifact, error
  failed_queries.json  queries that errored (SQL + error), for human takeover
  results/*.csv        one CSV per successful query (result extraction)
  run.log              db hash, sqlite version, execution order
"""
import argparse
import csv
import hashlib
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone

try:
    import pandas as pd
    HAS_PANDAS = True
except Exception:
    HAS_PANDAS = False


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def connect_readonly(path):
    # URI mode=ro guarantees we cannot mutate the authorized snapshot.
    uri = "file:%s?mode=ro" % path.replace("\\", "/")
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def list_tables(conn):
    rows = conn.execute(
        "SELECT name, type FROM sqlite_master WHERE type IN ('table','view') "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    return [{"name": r["name"], "type": r["type"]} for r in rows]


def table_columns(conn, table):
    rows = conn.execute("PRAGMA table_info(%s)" % table).fetchall()
    return [{"cid": r["cid"], "name": r["name"], "type": r["type"],
             "notnull": bool(r["notnull"]), "pk": r["pk"]} for r in rows]


def row_count(conn, table):
    try:
        return int(conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0])
    except Exception:
        return None


def foreign_keys(conn, table):
    try:
        rows = conn.execute("PRAGMA foreign_key_list(%s)" % table).fetchall()
        return [{"from": r["from"], "table": r["table"], "to": r["to"]} for r in rows]
    except Exception:
        return []


def column_stats(conn, table):
    """Per-column null + distinct counts (supports field interpretation + candidate keys)."""
    out = []
    for c in table_columns(conn, table):
        name = c["name"]
        nulls = distinct = None
        try:
            nulls = int(conn.execute("SELECT COUNT(*) FROM %s WHERE %s IS NULL" % (table, name)).fetchone()[0])
            distinct = int(conn.execute("SELECT COUNT(DISTINCT %s) FROM %s" % (name, table)).fetchone()[0])
        except Exception:
            pass
        out.append({"name": name, "null_count": nulls, "distinct_count": distinct})
    return out


def candidate_keys(conn, table, total_rows):
    """Columns whose distinct count equals the row count = candidate (unique) keys."""
    if not total_rows:
        return []
    return [s["name"] for s in column_stats(conn, table) if s["distinct_count"] == total_rows]


def suggest_join_keys(conn, tables):
    """Shared column names across >=2 tables = candidate join keys (review, don't trust).

    Adds a cardinality hint per table ('unique' vs 'duplicated' vs 'empty') so the
    '1' side and 'many' side of a one-to-many relationship are explicit — this is the
    guard against duplicate accumulation when joining a 1-row-per-entity table to a
    many-rows-per-entity table.
    """
    name_to_tables = {}
    for t in tables:
        for c in table_columns(conn, t["name"]):
            name_to_tables.setdefault(c["name"], []).append(t["name"])
    candidates = []
    for name, ts in name_to_tables.items():
        if len(ts) >= 2 and name.lower().endswith(("id", "_id", "key", "code")):
            cardinality = {}
            for tbl in ts:
                total = row_count(conn, tbl)
                distinct = None
                try:
                    distinct = conn.execute("SELECT COUNT(DISTINCT %s) FROM %s" % (name, tbl)).fetchone()[0]
                except Exception:
                    pass
                if total == 0:
                    cardinality[tbl] = "empty"
                elif distinct is not None and distinct == total:
                    cardinality[tbl] = "unique"
                else:
                    cardinality[tbl] = "duplicated"
            candidates.append({"column": name, "tables": sorted(set(ts)), "cardinality": cardinality})
    return candidates


def run_query(conn, sql, out_dir, qid):
    t0 = time.time()
    cur = conn.execute(sql)
    cols = [d[0] for d in cur.description] if cur.description else []
    rows = cur.fetchall()
    elapsed = round(time.time() - t0, 4)
    artifact = None
    if cols:
        artifact = "results/q%02d.csv" % qid
        path = os.path.join(out_dir, "results", "q%02d.csv" % qid)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for r in rows:
                w.writerow([None if v is None else v for v in r])
    return {"query_id": qid, "sql": sql, "status": "success", "columns": cols,
            "rows": len(rows), "seconds": elapsed, "artifact": artifact}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--query", default=None)
    ap.add_argument("--queries", default=None)
    ap.add_argument("--out", default="db_out")
    args = ap.parse_args()

    if not os.path.exists(args.db):
        print(json.dumps({"error": "db not found: %s" % args.db}, ensure_ascii=False))
        sys.exit(1)

    os.makedirs(args.out, exist_ok=True)
    os.makedirs(os.path.join(args.out, "results"), exist_ok=True)

    log = []
    def emit(msg):
        log.append("[%s] %s" % (datetime.now(timezone.utc).isoformat(timespec="seconds"), msg))

    emit("open read-only db=%s" % args.db)
    conn = connect_readonly(args.db)

    tables = list_tables(conn)
    schema = {"db_sha256": sha256(args.db), "tables": []}
    for t in tables:
        rows = row_count(conn, t["name"])
        schema["tables"].append({
            "name": t["name"], "type": t["type"],
            "row_count": rows,
            "columns": table_columns(conn, t["name"]),
            "column_stats": column_stats(conn, t["name"]),
            "candidate_keys": candidate_keys(conn, t["name"], rows),
            "foreign_keys": foreign_keys(conn, t["name"]),
        })
    schema["suggested_join_keys"] = suggest_join_keys(conn, tables)
    with open(os.path.join(args.out, "schema.json"), "w", encoding="utf-8") as f:
        json.dump(schema, f, ensure_ascii=False, indent=2)
    emit("tables=%d" % len(tables))

    queries = []
    if args.queries and os.path.exists(args.queries):
        with open(args.queries, "r", encoding="utf-8-sig") as f:
            loaded = json.load(f)
        if isinstance(loaded, list):
            queries = loaded
    if args.query:
        queries.append({"id": "cli", "sql": args.query})

    query_log = []
    failed = []
    qid = 0
    for q in queries:
        qid += 1
        sql = q.get("sql") if isinstance(q, dict) else str(q)
        try:
            entry = run_query(conn, sql, args.out, qid)
            query_log.append(entry)
            emit("query %d success rows=%d" % (qid, entry["rows"]))
        except Exception as e:
            err = str(e)
            query_log.append({"query_id": qid, "sql": sql, "status": "failed",
                              "columns": [], "rows": 0, "seconds": None,
                              "artifact": None, "error": err})
            failed.append({"query_id": qid, "sql": sql, "error": err})
            emit("query %d FAILED: %s" % (qid, err))

    with open(os.path.join(args.out, "query_log.json"), "w", encoding="utf-8") as f:
        json.dump(query_log, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "failed_queries.json"), "w", encoding="utf-8") as f:
        json.dump(failed, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "run.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
        f.write("sqlite=%s python=%s has_pandas=%s\n" % (sqlite3.sqlite_version, sys.version.split()[0], HAS_PANDAS))

    print(json.dumps({"tables": [t["name"] for t in tables],
                      "queries_run": qid,
                      "failed": len(failed),
                      "schema": os.path.join(args.out, "schema.json"),
                      "query_log": os.path.join(args.out, "query_log.json")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
