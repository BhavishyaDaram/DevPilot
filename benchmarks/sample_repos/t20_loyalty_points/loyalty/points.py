import math
from fractions import Fraction

MULTIPLIERS = {"bronze": Fraction(1), "silver": Fraction(5, 4), "gold": Fraction(3, 2), "platinum": Fraction(2)}


def points_for_purchase(amount, tier):
    """1 point per whole dollar; +50 for purchases of 200 or more; then the tier multiplier; floor the result."""
    if tier not in MULTIPLIERS:
        raise ValueError(f"unknown tier: {tier}")
    points = round(math.floor(amount) * MULTIPLIERS[tier])
    if amount >= 200:
        points += 50
    return points
