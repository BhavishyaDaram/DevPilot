from app.database.base import MetadataStore, StoreError


def open_store(settings) -> "MetadataStore":
    """The production metadata store: PostgreSQL."""
    from app.database.postgres_store import PostgresMetadataStore
    return PostgresMetadataStore(settings.database_url)


__all__ = ["MetadataStore", "StoreError", "open_store"]
