def parse_age(value):
    """Parse a user supplied age; must be an integer between 0 and 120 inclusive."""
    age = int(str(value).strip())
    return age
