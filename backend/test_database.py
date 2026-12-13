from sqlalchemy import select
from backend.database import SessionLocal
from backend.models import User, Application, License

with SessionLocal() as session:
    users = session.scalars(select(User)).all()

    for user in users:
        print(user.id, user.username, user.email)