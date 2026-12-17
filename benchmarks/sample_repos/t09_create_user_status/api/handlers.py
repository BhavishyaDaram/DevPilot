def create_user(payload, store):
    """Create a user. Returns (status_code, body)."""
    email = (payload or {}).get("email")
    if not email:
        return 400, {"error": "email is required"}
    if email in store:
        return 200, {"error": "user already exists"}
    store[email] = {"email": email, "name": payload.get("name", "")}
    return 200, store[email]
