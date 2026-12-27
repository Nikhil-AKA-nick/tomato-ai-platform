import re


PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)")),
    ("AADHAAR", re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)")),
]
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def sanitize(value):
    if isinstance(value, list):
        return [sanitize(v) for v in value]
    if isinstance(value, dict):
        return {k: sanitize(v) for k, v in value.items()}
    if isinstance(value, int) and len(str(value)) in (10, 12) and str(value).isdigit():
        return sanitize(str(value))
    if isinstance(value, str):
        text = value.translate(DIGITS)
        text = re.sub(
            r"((?:आधार|आधार संख्या|आधार नंबर)\s*[:：-]?\s*)(?:[0-9][ -]?){11}[0-9](?![0-9])",
            r"\1[AADHAAR]",
            text,
        )
        text = re.sub(
            r"((?:फ़ोन|फोन|मोबाइल|मोबाइल नंबर)\s*[:：-]?\s*)(?:[0-9][ -]?){9}[0-9](?![0-9])",
            r"\1[PHONE]",
            text,
        )
        for label, pattern in PATTERNS:
            text = pattern.sub(f"[{label}]", text)
        return text
    return value
