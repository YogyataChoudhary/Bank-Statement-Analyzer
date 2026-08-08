"""SQLite storage. One table, three indexes, nothing clever."""

import sqlite3

SCHEMA = """
create table if not exists txns (
    id           integer primary key,
    fingerprint  text not null unique,
    date         text not null,
    month        text not null,
    description  text not null,
    merchant     text,
    amount       real not null,
    category     text not null,
    source       text
);
create index if not exists txns_month    on txns(month);
create index if not exists txns_category on txns(category);
create index if not exists txns_date     on txns(date);
"""


def open_db(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def save(conn, txns, source):
    """Insert transactions, ignoring ones already in the database.

    The unique index on fingerprint does the duplicate check for us, which is
    a lot cheaper than reading the whole table into memory first.
    """
    added = 0
    duplicates = 0
    for t in txns:
        try:
            conn.execute(
                "insert into txns (fingerprint, date, month, description, merchant,"
                " amount, category, source) values (?, ?, ?, ?, ?, ?, ?, ?)",
                (t.fingerprint(), t.date, t.month(), t.description, t.merchant,
                 t.amount, t.category, source))
            added += 1
        except sqlite3.IntegrityError:
            duplicates += 1
    conn.commit()
    return added, duplicates


def retag(conn, rules, matcher):
    """Re-apply the rules to rows already stored.

    Needed because you always edit rules.txt after seeing what came out
    uncategorised, and re-importing every statement to pick up a one word
    change would be silly.
    """
    changed = 0
    rows = conn.execute("select id, description, category from txns").fetchall()
    for row in rows:
        new = matcher(row["description"], rules)
        if new != row["category"]:
            conn.execute("update txns set category = ? where id = ?", (new, row["id"]))
            changed += 1
    conn.commit()
    return changed, len(rows)


def months(conn):
    return [r["month"] for r in
            conn.execute("select distinct month from txns order by month")]


def count(conn):
    return conn.execute("select count(*) as n from txns").fetchone()["n"]
