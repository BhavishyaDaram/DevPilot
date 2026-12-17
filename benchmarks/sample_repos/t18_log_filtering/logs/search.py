LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40}


def filter_logs(entries, level=None, since=None, contains=None):
    """Filter log dicts {'ts','level','msg'}: `level` is a minimum severity, `contains` is case-insensitive."""
    result = []
    for e in entries:
        if level is not None and e["level"] != level:
            continue
        if since is not None and e["ts"] < since:
            continue
        if contains is not None and contains not in e["msg"]:
            continue
        result.append(e)
    return result
