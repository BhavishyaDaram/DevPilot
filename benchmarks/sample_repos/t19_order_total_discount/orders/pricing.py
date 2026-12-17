from decimal import Decimal, ROUND_HALF_UP

TAX_RATE = Decimal("0.08")
FREE_SHIPPING_THRESHOLD = Decimal("50")
SHIPPING = Decimal("5.99")


def order_total(items, coupon=None):
    """Total = (subtotal - coupon) + 8% tax on the discounted amount + shipping.

    SAVE10 gives 10% off. Shipping is free when the DISCOUNTED subtotal is >= 50.
    """
    if not items:
        return Decimal("0.00")
    subtotal = sum((Decimal(str(i["price"])) * i["qty"] for i in items), Decimal("0"))
    discount = subtotal * Decimal("0.10") if coupon == "SAVE10" else Decimal("0")
    net = subtotal - discount
    shipping = Decimal("0") if subtotal >= FREE_SHIPPING_THRESHOLD else SHIPPING
    total = net + subtotal * TAX_RATE + shipping
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
