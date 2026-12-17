def validate_email(email):
    """Return True if `email` looks like a valid address."""
    if not isinstance(email, str):
        return False
    email = email.strip()
    if email.count("@") != 1:
        return False
    local, domain = email.split("@")
    return True
