import random
import asyncio
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.db.models import User
from app.core.config import DATABASE_URL


engine = create_async_engine(DATABASE_URL, echo=False)

AsyncSessionLocal = sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False
)

statuses = ["pending", "active", "sent", "error"]


def generate_users(n=200):
    users = []

    for i in range(n):
        user = User(
            telegram_id=1000000000 + i,
            username=f"user{i}",
            first_name=f"Name{i}",
            last_name=f"Surname{i}",
            phone=f"+7900000{i:04d}",
            is_blocked=random.choice([True, False]),
            last_sent_at=None,
            status=random.choice(statuses),
            status_code=random.randint(0, 3),
            created_at=datetime.now(timezone.utc)
        )

        users.append(user)

    return users


async def main():
    async with AsyncSessionLocal() as session:

        users = generate_users(200)

        session.add_all(users)

        await session.commit()

    print("200 users inserted")


if __name__ == "__main__":
    asyncio.run(main())


#python -m app.utils.db_seed