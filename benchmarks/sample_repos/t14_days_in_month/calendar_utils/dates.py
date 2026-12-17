def is_leap_year(year):
    return year % 4 == 0


def days_in_month(year, month):
    """Number of days in a Gregorian calendar month."""
    if month == 2:
        return 29 if is_leap_year(year) else 28
    return 30 if month in (4, 6, 9, 11) else 31
