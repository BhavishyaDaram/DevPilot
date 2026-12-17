import json


class ConfigError(Exception):
    pass


def load_config(path, defaults):
    """Load JSON config from `path`, layered over `defaults`."""
    config = dict(defaults)
    with open(path, encoding="utf-8") as fh:
        loaded = json.load(fh)
    if not isinstance(loaded, dict):
        raise ConfigError(f"config in {path} must be a JSON object")
    config.update(loaded)
    return config
