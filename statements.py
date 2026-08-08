"""Reads bank statement CSVs and turns them into plain Txn objects."""

import csv
import hashlib
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime


class StatementError(Exception):
    pass


# Every bank names its columns differently. Rather than writing one parser per
# bank, we look for known aliases in the header row and map them onto our own
# field names. Adding support for a new bank is usually just a new alias here.
ALIASES = {
    "date": ["date", "txn date", "tran date", "transaction date", "value date",
             "posting date", "posted date"],
    "description": ["description", "narration", "particulars", "details", "remarks",
                    "transaction remarks", "transaction details"],
    "amount": ["amount", "amt", "transaction amount"],
    "debit": ["debit", "debit amount", "withdrawal", "withdrawal amt",
              "withdrawal amount", "dr"],
    "credit": ["credit", "credit amount", "deposit", "deposit amt",
               "deposit amount", "cr"],
}

DATE_FORMATS = ["%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%y",
                "%d-%b-%Y", "%d %b %Y", "%m/%d/%Y"]

CHANNEL_TAGS = {"upi", "neft", "imps", "pos", "atm", "ach", "ecs", "nach", "rtgs", "chq"}


@dataclass
class Txn:
    date: str           # kept as YYYY-MM-DD so SQLite sorts and filters it correctly
    description: str
    amount: float       # negative is money going out, positive is money coming in
    merchant: str = ""
    category: str = ""
    seq: int = 0        # see fingerprint()

    def month(self):
        return self.date[:7]

    def fingerprint(self):
        # Used as a unique key so re-importing the same file does not double
        # count. seq is what separates two genuinely identical transactions on
        # the same day (two 120 rupee coffees, for example) from an accidental
        # re-import of the same row.
        raw = "%s|%s|%.2f|%d" % (self.date, self.description, self.amount, self.seq)
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def parse_date(value):
    value = (value or "").strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def parse_amount(value):
    text = (value or "").strip()
    if not text:
        return None
    lowered = text.lower()
    # Some statements mark outgoing money with a Dr suffix or with brackets
    # instead of a minus sign.
    negative = lowered.endswith("dr") or (text.startswith("(") and text.endswith(")"))
    digits = re.sub(r"[^0-9.\-]", "", text)
    if digits in ("", "-", ".", "-."):
        return None
    try:
        amount = float(digits)
    except ValueError:
        return None
    return -abs(amount) if negative else amount


def clean_merchant(description):
    # Narrations are mostly reference numbers. Pull out the longest word-like
    # chunk so the top merchants report is actually readable.
    chunks = [c.strip() for c in re.split(r"[/|@:*\\]", description)]
    named = [c for c in chunks if re.search(r"[A-Za-z]{3}", c)]
    if not named:
        return description[:40]
    if len(named) > 1 and named[0].lower().strip("- ") in CHANNEL_TAGS:
        named = named[1:]
    best = max(named, key=len)
    return re.sub(r"\s+", " ", best).strip(" -").title()[:40]


def find_header(reader):
    # Bank exports usually have a few lines of account details and blank rows
    # above the real header, so walk down until a row looks like column names.
    for row in reader:
        cleaned = [c.strip().lower() for c in row]
        if any(c in ALIASES["date"] for c in cleaned):
            return row
    raise StatementError("no header row found, is this a statement export?")


def map_headers(header):
    found = {}
    for i, col in enumerate(header):
        key = col.strip().lower().replace(".", "")
        for field, names in ALIASES.items():
            if key in names and field not in found:
                found[field] = i
    if "date" not in found or "description" not in found:
        raise StatementError(
            "need a date and a description column, header was: " + ", ".join(header))
    if "amount" not in found and "debit" not in found and "credit" not in found:
        raise StatementError("no amount column and no debit/credit columns either")
    return found


def build_txn(row, cols):
    def cell(field):
        i = cols.get(field)
        if i is None or i >= len(row):
            return ""
        return row[i]

    date = parse_date(cell("date"))
    if date is None:
        return None

    description = " ".join(cell("description").split())
    if not description:
        return None

    amount = parse_amount(cell("amount"))
    if amount is None:
        debit = parse_amount(cell("debit"))
        credit = parse_amount(cell("credit"))
        if debit:
            amount = -abs(debit)
        elif credit:
            amount = abs(credit)
        else:
            return None

    return Txn(date=date, description=description, amount=amount,
               merchant=clean_merchant(description))


def read(path):
    """Return (transactions, rows_read, rows_skipped) for one statement file.

    A bad row is skipped rather than raised, because one broken line in a
    thousand should not throw away the whole import. The skip count is returned
    so the caller can warn if the file was unusually dirty.
    """
    txns = []
    rows_read = 0
    skipped = 0
    seen = Counter()

    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        cols = map_headers(find_header(reader))

        for row in reader:
            if not any(c.strip() for c in row):
                continue
            rows_read += 1
            txn = build_txn(row, cols)
            if txn is None:
                skipped += 1
                continue
            key = (txn.date, txn.description, round(txn.amount, 2))
            txn.seq = seen[key]
            seen[key] += 1
            txns.append(txn)

    return txns, rows_read, skipped
