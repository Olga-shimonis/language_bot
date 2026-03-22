import asyncio
import bot
from database import init_db

async def main():
    init_db()
    await bot.dp.start_polling(bot.bot)

if __name__ == "__main__":
    asyncio.run(main())