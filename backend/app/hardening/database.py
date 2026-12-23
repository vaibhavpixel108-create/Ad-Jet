from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_size=10,
    max_overflow=20,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def create_hardening_tables_for_local_development() -> None:
    """Local-only helper. Use Alembic migrations in every shared/production environment."""
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
