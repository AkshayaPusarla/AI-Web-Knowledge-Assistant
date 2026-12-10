
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = "sqlite:///./knowledge_assistant.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


def create_tables():
    Base.metadata.create_all(bind=engine)

    # SQLite create_all does not add columns to existing tables.
    # Preserve existing data while adding optional AI category fields.
    with engine.begin() as connection:
        columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(websites)"))
        }
        if "category" not in columns:
            connection.execute(text("ALTER TABLE websites ADD COLUMN category VARCHAR(80)"))
        if "category_confidence" not in columns:
            connection.execute(text("ALTER TABLE websites ADD COLUMN category_confidence FLOAT"))
