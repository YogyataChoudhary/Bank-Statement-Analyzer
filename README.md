# Bank Statement Analyzer

A command line tool that reads bank statement CSV exports, tags every
transaction with a category, and tells you where your money actually went.

Banks give you a list of rows and a balance. They do not tell you that you
spent 8,800 on food delivery last month, up from 9,700 the month before. This
does that.

No third party libraries. Python 3.8 or newer, standard library only.

## Setup

```
git clone <your repo url>
cd bank-statement-analyzer
```

That is it. There is nothing to install.

## Usage

Load one or more statements:

```
python analyze.py import data/sample_statement_1.csv data/sample_statement_2.csv
```

```
sample_statement_1.csv: 203 rows read, 3 skipped, 200 saved, 0 already present
sample_statement_2.csv: 58 rows read, 0 skipped, 58 saved, 0 already present
```

Money in and out per month, plus where it went:

```
python analyze.py summary
```

```
Month           In        Out         Net  Txns
-------  ---------  ---------  ----------  ----
2025-02  68,500.00  93,510.34  -25,010.34    65
2025-03  68,500.00  95,010.80  -26,510.80    75
2025-04  68,500.00  80,568.16  -12,068.16    60
2025-05  68,500.00  79,863.58  -11,363.58    58
```

One month in detail, compared against the month before it:

```
python analyze.py month 2025-04
```

```
Category             Spent  Txns  vs 2025-03
---------------  ---------  ----  ----------
Rent             18,000.00     1         +0%
Shopping         17,104.32     8        -11%
Investments      10,000.00     1         +0%
Food and Dining   8,800.09    17         -9%
Groceries         7,444.36     7        -27%
Cash              4,567.27     1        -59%
Utilities         4,288.78     4        +30%
```

Other commands:

```
python analyze.py merchants --month 2025-05 --top 20
python analyze.py unknown              # transactions no rule matched
python analyze.py retag                # re-apply rules.txt to stored rows
python analyze.py export spend.csv     # category totals as CSV
```

Global options: `--db` to point at a different SQLite file, `--rules` to point
at a different rules file.

## How categorisation works

`rules.txt` is a plain text file of `Category = keyword, keyword` lines. If a
keyword appears anywhere in the transaction description, the transaction gets
that category. The first matching category wins, so specific rules go above
broad ones.

Workflow is meant to be: import, run `unknown`, add the merchants you see to
`rules.txt`, run `retag`. No re-import needed.

Keywords must be at least four characters. Shorter ones cause silent damage.
`act` for ACT Fibernet matched every description containing the word
"transaction", which quietly tagged half the file as Utilities.

## Handling different banks

Statements do not share a format. This one deals with it by looking for known
column name aliases instead of assuming fixed positions:

- header row can be anywhere in the first few lines, since exports usually
  start with account details and blank rows
- `Date`, `Txn Date`, `Value Date` and similar all map to one field
- money can arrive as separate `Withdrawal` and `Deposit` columns, or a single
  `Amount` column with a `Dr` / `Cr` suffix, or bracketed negatives
- eight date formats are tried in turn

The two files in `data/` use two different layouts on purpose.

## Duplicate handling

Every row gets a SHA1 fingerprint of its date, description, amount and its
position among identical rows in the same file. That fingerprint has a unique
index on it in SQLite, so importing the same statement twice adds nothing. The
position part matters: two 240 rupee coffees on the same day are two real
transactions, not a duplicate, and dropping one would silently lose money.

## Known limitations

- If a statement has a single amount column with no sign and no Dr/Cr marker,
  everything is read as incoming. There is no reliable way to guess.
- Categories are keyword based. A merchant that changes its billing name needs
  a new keyword.
- Multi currency statements are not handled.
