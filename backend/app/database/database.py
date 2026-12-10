
from sqlalchemy import create_engine, inspect, text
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

    # create_all does not add columns to existing SQLite tables.
    inspector = inspect(engine)
    if "websites" in inspector.get_table_names():
        existing_columns = {column["name"] for column in inspector.get_columns("websites")}
        with engine.begin() as connection:
            if "category" not in existing_columns:
                connection.execute(text("ALTER TABLE websites ADD COLUMN category VARCHAR(80)"))
            if "category_confidence" not in existing_columns:
                connection.execute(text("ALTER TABLE websites ADD COLUMN category_confidence FLOAT"))
