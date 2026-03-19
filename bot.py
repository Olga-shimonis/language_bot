import asyncio
import logging
from aiogram import Bot, Dispatcher, types
from aiogram.filters.command import Command
import os
from dotenv import load_dotenv
import json
from groq import Groq
import re
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, AIMessage

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import RunnableWithMessageHistory
from langchain_community.chat_message_histories import SQLChatMessageHistory


load_dotenv()
logging.basicConfig(level=logging.INFO)


bot = Bot(token=os.getenv("BOT_TOKEN"))
#data_base = psycopg2.connect(os.getenv("DATABASE_URL"))

client = Groq(api_key=os.getenv('AI_API_KEY'))





def get_memory_for_user(user_id: int):
    return SQLChatMessageHistory(
        session_id=str(user_id),
        connection_string="sqlite:///chat_history.db"
    )

# Диспетчер
dp = Dispatcher()
pool = None











@dp.message()
async def handle_message(message: types.Message):
    user_text = message.text
    user_id = message.from_user.id
    #mode = 'write_text'
    '''history = get_memory_for_user(user_id)
    messages = [{"role": "system", "content": 'Ты ассистент Telegram-бота по изучению английского языка'}]

    for msg in history.messages[-5:]:
        role = "user" if msg.type == "human" else "system"
        messages.append({"role": role, "content": msg.content})

    messages.append({"role": 'user', "content": user_text})'''




    response = client.chat.completions.create(
        model="qwen/qwen3-32b",
        messages= [
                {"role": "system", "content": 'Ты ассистент Telegram-бота по изучению английского языка'},
                {"role": "user", "content": user_text}

        ],
        tools=[
            {
                "type": "function",
                "function": {
                    "name": "write_text",
                    "description": "Сгенерировать текст на английском языке",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "level": {"type": "string",
                                           "description": "Определи уровень текста по сложности, которую просит пользователь, если пользователь не указал сложность, то присвой средний уровень, не спрашивай дополнительно об этом"},
                            "topic": {"type": "string",
                                           "description": "Определи тему, на которую пользователь просит написать текст,  если пользователь не указал тему, то выбери любую, не спрашивай дополнительно об этом"}

                        },
                        "required": ["level", "topic"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "translate_word",
                    "description": "Перевести слово на русский",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "word": {"type": "string",
                                      "description": "Определить слово, которое пользователь просит перевести на русский язык. Если пользователь отправляет в запросе только одно слово на английском и больше ничего, то его надо перевести"},


                        },
                        "required": ["word"]
                    }
                }
            }
        ]


    )
    reply_message = response.choices[0].message

    #await message.answer(response.choices[0].message.content)
    if reply_message.tool_calls:
        tool_call = reply_message.tool_calls[0]
        function_name = tool_call.function.name
        args = json.loads(tool_call.function.arguments)
        print(args)

        if function_name == "write_text":
            completion = client.chat.completions.create(
                model="openai/gpt-oss-20b",
                messages=[
                    {
                        "role": "user",
                        "content": f"Cгенерируй текст на английском языке для практики чтения, уровень {args["level"]}, на тему {args["topic"]} примерно 300 слов. В конце текста добавь фразу о том, что если какие-то слова непонятны, напиши"
                    }
                ]
            )
            #await message.answer(completion.choices[0].message.content)

        elif function_name == "translate_word":
            completion = client.chat.completions.create(
                model="qwen/qwen3-32b",
                messages=[
                    {
                        "role": "user",
                        "content": f"Bывести сообщение в формате: слово {args['word']} в начальной форме, перевод на русский язык, 2-3 примера предложения с использованием этого слова с переводом. В конце спроси на русском нужно ли добавить это слово в список изучаемых . Respond directly to the user. Do not include your internal thought process or any <think> tags in your output."
                    }
                ]
            )


        else:
            completion = client.chat.completions.create(
                model="openai/gpt-oss-20b",
                messages=[
                    {
                        "role": "user",
                        "content": user_text
                    }
                ]
            )

        #history.add_user_message(completion.choices[0].message.content)
        output_massage = re.sub(r'<think>.*?</think>', '', completion.choices[0].message.content, flags=re.DOTALL).strip()
        await message.answer(output_massage)





    else:
        await message.answer(reply_message.content)










async def main():
    #await init_db()
    await dp.start_polling(bot)





if __name__ == "__main__":
    asyncio.run(main())