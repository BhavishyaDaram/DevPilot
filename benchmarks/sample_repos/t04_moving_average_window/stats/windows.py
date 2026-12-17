def moving_average(values, window):
    """Average of every full sliding window."""
    if window < 1:
        raise ValueError("window must be >= 1")
    return [sum(values[i:i + window]) / window for i in range(len(values) - window)]
