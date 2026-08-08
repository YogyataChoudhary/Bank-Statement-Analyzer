"""Keyword rules that decide which category a transaction belongs to."""

UNKNOWN = "Uncategorised"

# Anything shorter than this matches far too much. "act" for ACT Fibernet was
# hitting every row containing the word "transaction".
MIN_KEYWORD_LEN = 4


def load_rules(path):
    """Read rules.txt into a list of (category, [keywords]).

    Order is preserved on purpose. The first category with a matching keyword
    wins, so specific rules belong above general ones.
    """
    rules = []
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise ValueError(
                    "%s line %d: expected 'Category = keyword, keyword'" % (path, lineno))
            name, raw = line.split("=", 1)
            name = name.strip()
            words = []
            for w in raw.split(","):
                w = w.strip().lower()
                if not w:
                    continue
                if len(w) < MIN_KEYWORD_LEN:
                    raise ValueError(
                        "%s line %d: keyword '%s' is too short, it will match "
                        "unrelated transactions" % (path, lineno, w))
                words.append(w)
            if name and words:
                rules.append((name, words))
    if not rules:
        raise ValueError("%s has no usable rules in it" % path)
    return rules


def match(description, rules):
    text = description.lower()
    for name, words in rules:
        for word in words:
            if word in text:
                return name
    return UNKNOWN
