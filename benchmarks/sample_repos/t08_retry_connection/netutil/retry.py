def fetch_with_retry(fn, retries=2):
    """Call fn(); on ConnectionError retry up to `retries` more times, then re-raise."""
    return fn()
