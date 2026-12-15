import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker, DeclarativeBase

# loading environment variables
load_dotenv()

DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")


# constructing the database URl
DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=int(DB_PORT),
    database=DB_NAME
)

#create the database engine 
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True
    )
SessionLocal = sessionmaker(bind=engine)

class Base(DeclarativeBase):
    pass


if __name__ == "__main__":
    from backend.models import User

    with SessionLocal() as session:
        user = session.get(User, 1)

        print(user.username)
        print(user.email)


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()