#!/usr/bin/env python3
"""Bank statement analyzer.

    python analyze.py import data/sample_statement_1.csv
    python analyze.py summary
    python analyze.py month 2025-04
"""

import argparse
import csv
import os
import sys

import categorize
import report
import statements
import store


def cmd_import(conn, args):
    rules = categorize.load_rules(args.rules)
    for path in args.files:
        name = os.path.basename(path)
        try:
            txns, read_count, skipped = statements.read(path)
        except FileNotFoundError:
            print("%s: file not found" % name, file=sys.stderr)
            continue
        except statements.StatementError as err:
            print("%s: %s" % (name, err), file=sys.stderr)
            continue

        for t in txns:
            t.category = categorize.match(t.description, rules)

        added, dupes = store.save(conn, txns, name)
        print("%s: %d rows read, %d skipped, %d saved, %d already present"
              % (name, read_count, skipped, added, dupes))

        if read_count and skipped / read_count > 0.1:
            print("  more than 10%% of rows in %s could not be parsed, worth a look"
                  % name, file=sys.stderr)


def cmd_summary(conn, args):
    if store.count(conn) == 0:
        print("database is empty, import a statement first")
        return
    print(report.render_summary(conn))
    print()
    print(report.render_merchants(conn, limit=args.top))


def cmd_month(conn, args):
    print(report.render_month(conn, args.month))
    print()
    print(report.render_merchants(conn, month=args.month, limit=args.top))


def cmd_merchants(conn, args):
    print(report.render_merchants(conn, month=args.month, limit=args.top))


def cmd_unknown(conn, args):
    print(report.render_unknowns(conn, args.limit))


def cmd_retag(conn, args):
    rules = categorize.load_rules(args.rules)
    changed, total = store.retag(conn, rules, categorize.match)
    print("re-tagged %d of %d transactions" % (changed, total))


def cmd_export(conn, args):
    rows = report.spend_by_category(conn, args.month)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["category", "spent", "transactions"])
        for r in rows:
            writer.writerow([r["category"], round(r["spent"], 2), r["n"]])
    print("wrote %d categories to %s" % (len(rows), args.out))


def build_parser():
    p = argparse.ArgumentParser(description="Analyse bank statement CSV exports.")
    p.add_argument("--db", default="statements.db", help="sqlite file to use")
    p.add_argument("--rules", default="rules.txt", help="categorisation rules file")
    sub = p.add_subparsers(dest="command", required=True)

    imp = sub.add_parser("import", help="load one or more statement CSVs")
    imp.add_argument("files", nargs="+")
    imp.set_defaults(func=cmd_import)

    summ = sub.add_parser("summary", help="money in and out per month")
    summ.add_argument("--top", type=int, default=10)
    summ.set_defaults(func=cmd_summary)

    mon = sub.add_parser("month", help="category breakdown for one month")
    mon.add_argument("month", help="YYYY-MM")
    mon.add_argument("--top", type=int, default=10)
    mon.set_defaults(func=cmd_month)

    mer = sub.add_parser("merchants", help="where the money actually goes")
    mer.add_argument("--month")
    mer.add_argument("--top", type=int, default=15)
    mer.set_defaults(func=cmd_merchants)

    unk = sub.add_parser("unknown", help="transactions no rule matched")
    unk.add_argument("--limit", type=int, default=20)
    unk.set_defaults(func=cmd_unknown)

    ret = sub.add_parser("retag", help="re-apply rules.txt to stored rows")
    ret.set_defaults(func=cmd_retag)

    exp = sub.add_parser("export", help="write category totals to a CSV")
    exp.add_argument("out")
    exp.add_argument("--month")
    exp.set_defaults(func=cmd_export)
    return p


def main():
    args = build_parser().parse_args()
    conn = store.open_db(args.db)
    try:
        args.func(conn, args)
    except (ValueError, OSError) as err:
        print("error: %s" % err, file=sys.stderr)
        return 1
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
