import asyncio
from app.db.session import engine
from app.db.models import Base
from app.db import models


async def create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


asyncio.run(create_tables())


#python -m app.utils.create_db