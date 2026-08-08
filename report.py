"""Report queries and the plain text tables they print into."""

from categorize import UNKNOWN


def money(value):
    return "{:,.2f}".format(value)


def table(headers, rows):
    if not rows:
        return "  nothing to show"
    body = [[str(c) for c in r] for r in rows]
    widths = [len(h) for h in headers]
    for r in body:
        for i, cell in enumerate(r):
            widths[i] = max(widths[i], len(cell))

    def line(cells):
        # first column reads better left aligned, numbers read better right
        out = [cells[0].ljust(widths[0])]
        out += [cells[i].rjust(widths[i]) for i in range(1, len(cells))]
        return "  ".join(out)

    parts = [line(headers), "  ".join("-" * w for w in widths)]
    parts += [line(r) for r in body]
    return "\n".join(parts)


def previous_month(month):
    year, mon = int(month[:4]), int(month[5:7])
    if mon == 1:
        return "%d-12" % (year - 1)
    return "%04d-%02d" % (year, mon - 1)


def monthly(conn):
    return conn.execute("""
        select month,
               sum(case when amount > 0 then amount else 0 end) as money_in,
               sum(case when amount < 0 then -amount else 0 end) as money_out,
               sum(amount) as net,
               count(*) as n
        from txns
        group by month
        order by month
    """).fetchall()


def spend_by_category(conn, month=None):
    if month:
        return conn.execute("""
            select category, sum(-amount) as spent, count(*) as n
            from txns where amount < 0 and month = ?
            group by category order by spent desc
        """, (month,)).fetchall()
    return conn.execute("""
        select category, sum(-amount) as spent, count(*) as n
        from txns where amount < 0
        group by category order by spent desc
    """).fetchall()


def top_merchants(conn, month=None, limit=10):
    if month:
        return conn.execute("""
            select merchant, sum(-amount) as spent, count(*) as n
            from txns where amount < 0 and month = ?
            group by merchant order by spent desc limit ?
        """, (month, limit)).fetchall()
    return conn.execute("""
        select merchant, sum(-amount) as spent, count(*) as n
        from txns where amount < 0
        group by merchant order by spent desc limit ?
    """, (limit,)).fetchall()


def unknowns(conn, limit=20):
    return conn.execute("""
        select date, description, amount
        from txns where category = ?
        order by abs(amount) desc limit ?
    """, (UNKNOWN, limit)).fetchall()


def unknown_share(conn):
    row = conn.execute("""
        select sum(case when category = ? then -amount else 0 end) as unknown,
               sum(-amount) as total
        from txns where amount < 0
    """, (UNKNOWN,)).fetchone()
    if not row["total"]:
        return 0.0
    return 100.0 * row["unknown"] / row["total"]


def render_summary(conn):
    rows = [(r["month"], money(r["money_in"]), money(r["money_out"]),
             money(r["net"]), r["n"]) for r in monthly(conn)]
    return table(["Month", "In", "Out", "Net", "Txns"], rows)


def render_month(conn, month):
    current = spend_by_category(conn, month)
    if not current:
        return "no transactions found for %s" % month

    before = {r["category"]: r["spent"] for r in
              spend_by_category(conn, previous_month(month))}

    rows = []
    for r in current:
        old = before.get(r["category"])
        if old:
            delta = "{:+.0f}%".format(100.0 * (r["spent"] - old) / old)
        else:
            delta = "new"
        rows.append((r["category"], money(r["spent"]), r["n"], delta))

    total = sum(r["spent"] for r in current)
    rows.append(("TOTAL", money(total), sum(r["n"] for r in current), ""))
    header = ["Category", "Spent", "Txns", "vs " + previous_month(month)]
    return table(header, rows)


def render_merchants(conn, month=None, limit=10):
    rows = [(r["merchant"] or "?", money(r["spent"]), r["n"])
            for r in top_merchants(conn, month, limit)]
    return table(["Merchant", "Spent", "Txns"], rows)


def render_unknowns(conn, limit=20):
    rows = [(r["description"][:60], r["date"], money(r["amount"]))
            for r in unknowns(conn, limit)]
    body = table(["Description", "Date", "Amount"], rows)
    return "%s\n\n%.1f%% of total spend is still uncategorised." % (
        body, unknown_share(conn))
