from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker
import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'support_tickets.db'}")
database_url = make_url(DATABASE_URL)
if (
    database_url.get_backend_name() == "sqlite"
    and database_url.database not in (None, "", ":memory:")
    and not Path(database_url.database).is_absolute()
):
    DATABASE_URL = database_url.set(
        database=str((BASE_DIR / database_url.database).resolve())
    ).render_as_string(hide_password=False)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """Yield a database session and always close it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
