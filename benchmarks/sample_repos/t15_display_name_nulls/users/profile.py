def display_name(user):
    """Nickname if set, else 'First Last', else 'Anonymous'."""
    if user["nickname"]:
        return user["nickname"]
    return f"{user['first']} {user['last']}".strip()
