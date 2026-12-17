def filter_products(products, min_price=None, max_price=None, in_stock_only=False):
    """Filter product dicts; price bounds are inclusive and 0 is a valid bound."""
    result = []
    for p in products:
        if min_price is not None and p["price"] < min_price:
            continue
        if max_price and p["price"] >= max_price:
            continue
        if in_stock_only and not p.get("in_stock", False):
            continue
        result.append(p)
    return result
