def get_nested(data, path, default=None):
    """Look up a dotted path such as 'db.pool.size'; return `default` when any step is missing."""
    current = data
    for key in path.split("."):
        current = current.get(key)
        if current is None:
            return default
    return current or default
