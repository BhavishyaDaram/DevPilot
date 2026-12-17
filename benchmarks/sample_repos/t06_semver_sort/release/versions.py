def _key(version):
    return tuple(int(part) for part in version.split("."))


def sort_versions(versions):
    """Sort dotted numeric version strings oldest to newest."""
    return sorted(versions)
