import asyncio
from app.db.session import engine
from app.db.models import Base
from app.db import models  # чтобы SQLAlchemy "увидел" все модели

async def drop_tables():
    """
    Удаляет все таблицы, которые описаны в Base.metadata
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    print("Все таблицы удалены!")

if __name__ == "__main__":
    asyncio.run(drop_tables())


#python -m app.utils.drop_db