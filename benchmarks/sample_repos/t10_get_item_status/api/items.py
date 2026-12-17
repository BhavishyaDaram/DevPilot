def get_item(item_id, db):
    """Return (status_code, body) for GET /items/<id>."""
    try:
        return 200, db[int(item_id)]
    except Exception:
        return 500, {"error": "internal error"}
