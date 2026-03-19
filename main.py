import asyncio
import bot


async def main():
    #await init_db()
    await bot.dp.start_polling(bot.bot)





if __name__ == "__main__":
    asyncio.run(main())
