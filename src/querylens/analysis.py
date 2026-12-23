"""Structural SQL diagnostics and narrowly scoped SQLite experiments."""

import hashlib
import sqlite3
from collections import Counter, defaultdict, deque
from contextlib import closing

import sqlglot
from sqlglot import exp
from sqlglot.optimizer.scope import traverse_scope

from .benchmark import snapshot
from .database import deadline


def _parse(sql, dialect):
    if not sql.strip() or len(sql) > 65536:
        raise ValueError("Expected 1–65536 SQL characters")
    statements = sqlglot.parse(sql, read=dialect)
    if (
        len(statements) != 1
        or statements[0] is None
        or isinstance(statements[0], exp.Command)
    ):
        raise ValueError("Expected one supported SQL statement")
    return statements[0]


def analyze(sql: str, dialect="sqlite"):
    tree = _parse(sql, dialect)

    def render(node):
        return node.sql(dialect=dialect, normalize=True, comments=False)

    normalized = render(tree)
    shape = tree.transform(
        lambda n: exp.Placeholder() if isinstance(n, exp.Literal) else n
    )
    scopes = traverse_scope(tree)
    virtual = {
        id(t) for s in scopes for t in s.tables if t.name in s.cte_sources and not t.db
    }
    tables = sorted(
        {
            render(
                exp.Table(
                    this=t.this.copy(),
                    db=t.args.get("db"),
                    catalog=t.args.get("catalog"),
                )
            )
            for t in tree.find_all(exp.Table)
            if id(t) not in virtual
        }
    )
    predicates = []
    joins = []
    diagnostics = []
    for scope_id, scope in enumerate(scopes):
        query = scope.expression
        left = query.args.get("from_")
        prior = [left.this.alias_or_name] if left else []
        for join in query.args.get("joins") or []:
            condition = join.args.get("on")
            deps = (
                {c.table for c in condition.find_all(exp.Column) if c.table in prior}
                if condition
                else set()
            )
            right = join.this.alias_or_name
            joins.append(
                {
                    "scope": scope_id,
                    "left": sorted(deps) or prior.copy(),
                    "right": right,
                    "condition": render(condition) if condition else None,
                }
            )
            prior.append(right)
    for p in tree.find_all(exp.Predicate):
        if not p.find_ancestor(exp.Where, exp.Having, exp.Join):
            continue
        kind = (
            "equality"
            if isinstance(p, (exp.EQ, exp.In, exp.Is))
            else "range"
            if isinstance(p, (exp.LT, exp.LTE, exp.GT, exp.GTE, exp.Between))
            else "other"
        )
        eligible = (
            isinstance(p.this, exp.Column)
            and kind != "other"
            and not p.find_ancestor(exp.Not)
        )
        predicates.append({"sql": render(p), "kind": kind, "index_eligible": eligible})
        if not eligible and isinstance(p.this, exp.Func):
            diagnostics.append("Check expression index coverage for " + render(p.this))
    if tree.args.get("order") and tree.args.get("group"):
        diagnostics.append("Inspect the plan for separate grouping and sorting steps")
    if any(
        n > 1
        for n in Counter(
            render(f)
            for f in tree.find_all(exp.Func)
            if not isinstance(f, exp.Connector)
        ).values()
    ):
        diagnostics.append(
            "Repeated expression found. Check whether it can be computed once"
        )
    if tree.find(exp.Subquery):
        diagnostics.append("Check nested plans for repeated correlated scans")
    counts = Counter(node.key for node in tree.walk())
    return {
        "normalized": normalized,
        "fingerprint": hashlib.sha256(
            (dialect + "\n" + render(shape)).encode()
        ).hexdigest(),
        "tables": tables,
        "columns": sorted({render(c) for c in tree.find_all(exp.Column)}),
        "predicates": predicates,
        "joins": joins,
        "features": {"nodes": sum(counts.values()), "operators": dict(counts)},
        "diagnostics": diagnostics,
    }


def duplicate_groups(ops, dialect="sqlite"):
    groups = defaultdict(list)
    for op in ops:
        groups[analyze(op.sql, dialect)["fingerprint"]].append(op.id)
    return [ids for ids in groups.values() if len(ids) > 1]


def plan_graph(plan):
    children = defaultdict(list)
    ids = {row["id"] for row in plan}
    if len(ids) != len(plan):
        raise ValueError("Duplicate plan node")
    roots = []
    for row in plan:
        if row["parent"] in ids:
            children[row["parent"]].append(row["id"])
        else:
            roots.append(row["id"])
    bfs = []
    queue = deque(roots)
    while queue:
        node = queue.popleft()
        bfs.append(node)
        queue.extend(children[node])
    if len(bfs) != len(ids):
        raise ValueError("Cyclic plan")
    stack = roots[::-1]
    dfs = []
    while stack:
        node = stack.pop()
        dfs.append(node)
        stack.extend(reversed(children[node]))
    return {"nodes": plan, "roots": roots, "bfs": bfs, "dfs": dfs}


def join_order(sizes, edges):
    """Minimize sum of intermediate cardinality estimates over connected left-deep plans."""
    if not 1 <= len(sizes) <= 8 or any(not 1 <= v <= 10**12 for v in sizes.values()):
        raise ValueError("Expected 1–8 bounded, nonempty relations")
    if any(
        a not in sizes or b not in sizes or a == b or not 0 < s <= 1
        for (a, b), s in edges.items()
    ):
        raise ValueError("Invalid edge or selectivity")
    layer = {frozenset([name]): (n, [name], n) for name, n in sizes.items()}
    for _ in range(len(sizes) - 1):
        nxt = {}
        for subset, (cost, path, rows) in layer.items():
            for name in sorted(sizes.keys() - subset):
                factors = [
                    s
                    for (a, b), s in edges.items()
                    if (a == name and b in subset) or (b == name and a in subset)
                ]
                if not factors:
                    continue
                estimate = rows * sizes[name]
                for factor in factors:
                    estimate *= factor
                key = subset | {name}
                option = (cost + estimate, path + [name], estimate)
                if key not in nxt or option < nxt[key]:
                    nxt[key] = option
        layer = nxt
    if not layer:
        raise ValueError("Disconnected graph")
    cost, path, _ = layer[frozenset(sizes)]
    return {"order": path, "estimated_cost": cost}


def rewrite(path, sql, params=()):
    """Remove a top-level AND 1=1 only. Compare typed results on this snapshot."""
    tree = _parse(sql, "sqlite")
    result = {
        "status": "skipped",
        "original": sql,
        "candidate": None,
        "reason": "Requires a simple deterministic SELECT with a redundant AND 1=1",
    }
    where = tree.args.get("where")
    if (
        not isinstance(tree, exp.Select)
        or not where
        or not isinstance(where.this, exp.And)
        or tree.find(
            exp.Limit,
            exp.Offset,
            exp.Subquery,
            exp.CTE,
            exp.Join,
            exp.DML,
            exp.CurrentTimestamp,
        )
        or any(not isinstance(f, exp.Connector) for f in tree.find_all(exp.Func))
        or len(list(tree.find_all(exp.Table))) != 1
    ):
        return result
    condition = where.this
    if condition.expression != sqlglot.parse_one("1=1"):
        return result
    where.set("this", condition.this.copy())
    candidate = tree.sql(dialect="sqlite", comments=False)
    with closing(sqlite3.connect(":memory:")) as db:
        snapshot(path, db)
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        deadline(db)
        table = tree.find(exp.Table)
        if not db.execute(
            "SELECT 1 FROM pragma_table_list WHERE schema='main' AND type='table' AND name=? COLLATE NOCASE",
            (table.name,),
        ).fetchone():
            return result

        def execute(statement):
            cursor = db.execute(statement, params)
            rows = cursor.fetchmany(10001)
            if len(rows) > 10000:
                raise ValueError("Rewrite check limited to 10000 rows")
            typed = [tuple((type(v).__name__, v) for v in row) for row in rows]
            return cursor.description, typed if tree.args.get("order") else Counter(
                typed
            )

        if execute(sql) != execute(candidate):
            return dict(result, status="rejected", reason="Snapshot results differ")
    return dict(
        result,
        status="verified",
        candidate=candidate,
        reason="Redundant conjunction removed. Results match on this snapshot and parameter set only",
    )
