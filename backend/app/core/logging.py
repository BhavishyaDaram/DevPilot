import logging
import re

_SECRETS = re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[0-9A-Za-z_\-]{35}|Bearer\s+[A-Za-z0-9._\-]+")


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _SECRETS.sub("***", str(record.msg))
        if record.args:
            record.args = tuple(_SECRETS.sub("***", str(a)) if isinstance(a, str) else a for a in record.args)
        return True


def setup_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger("devpilot")
    if root.handlers:
        return
    h = logging.StreamHandler()
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    h.addFilter(RedactFilter())
    root.addHandler(h)
    root.setLevel(level)
