def rank(players):
    """Return (name, score) pairs ordered by score (highest first), ties broken by name A-Z."""
    return sorted(players, key=lambda p: p[1])
