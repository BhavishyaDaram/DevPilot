def shipping_cost(weight_kg):
    """Shipping tiers: <=1kg 5.00, <=5kg 10.00, <=20kg 25.00. Heavier or non-positive weights are invalid."""
    if weight_kg <= 0:
        raise ValueError("weight must be positive")
    if weight_kg < 1:
        return 5.0
    if weight_kg < 5:
        return 10.0
    if weight_kg < 20:
        return 25.0
    raise ValueError("parcel too heavy")
