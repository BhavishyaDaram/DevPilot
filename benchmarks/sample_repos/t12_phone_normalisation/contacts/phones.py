import re


def normalize_phone(raw):
    """Normalise a North American phone number to E.164 (+1XXXXXXXXXX)."""
    digits = re.sub(r"\D", "", raw)
    return "+1" + digits
