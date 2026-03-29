import asyncio
import logging
from aiogram import Bot, Dispatcher, types
from aiogram.filters.command import Command
import os
from dotenv import load_dotenv
import json
from groq import Groq
import re
from aiogram.filters import Filter
from database import (
    init_db, add_user, save_word, get_user_words,
    get_last_text, save_generated_text,
    update_user_level, get_user_level, get_connection
)
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton
import random



load_dotenv()
logging.basicConfig(level=logging.INFO)

bot = Bot(token=os.getenv('BOT_TOKEN'))
client = Groq(api_key=os.getenv('AI_API_KEY'))

dp = Dispatcher()
test_sessions = {}
comprehension_sessions = {}
vocab_quiz_sessions = {}
vocab_manage_states = {}
_last_translated = {}
vocab_task_states = {}
vocab_task_number = {}
choise_filter = {}
est_task_states = {}

def escape_markdown(text: str) -> str:
    if not text:
        return ""
    chars = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
    for char in chars:
        text = text.replace(char, '\\' + char)
    return text


class InTestFilter(Filter):
    async def __call__(self, event: types.Message) -> bool:
        user_id = event.from_user.id
        if event.text and event.text.startswith('/'):
            return False
        return user_id in test_sessions and test_sessions[user_id].get("started", False)


class InComprehensionFilter(Filter):
    async def __call__(self, event: types.Message) -> bool:
        user_id = event.from_user.id
        if event.text and event.text.startswith('/'):
            return False
        return user_id in comprehension_sessions and comprehension_sessions[user_id].get("started", False)


class InVocabQuizFilter(Filter):
    async def __call__(self, event: types.Message) -> bool:
        user_id = event.from_user.id
        if event.text and event.text.startswith('/'):
            return False
        return user_id in vocab_quiz_sessions and vocab_quiz_sessions[user_id].get("started", False)

class InVocabManageFilter(Filter):
    async def __call__(self, event: types.Message) -> bool:
        user_id = event.from_user.id
        if event.text and event.text.startswith('/'):
            return False
        #return user_id in vocab_manage_states and vocab_manage_states[user_id].get("active", False)
        return user_id in vocab_manage_states


class InVocabTaskFilter(Filter):
    async def __call__(self, event: types.Message) -> bool:
        user_id = event.from_user.id
        if event.text and event.text.startswith('/'):
            return False
        return user_id in vocab_task_states and vocab_task_states[user_id].get("started", False)

class InEstimateTaskFilter(Filter):
    async def __call__(self, event: types.Message) -> bool:
        user_id = event.from_user.id
        if event.text and event.text.startswith('/'):
            return False
        return user_id in est_task_states and est_task_states[user_id].get("started", False)

class InChoiseFilter(Filter):
    async def __call__(self, event: types.Message) -> bool:
        user_id = event.from_user.id
        if event.text and event.text.startswith('/'):
            return False
        return user_id in choise_filter

@dp.message(Command("test"))
async def start_test(message: types.Message):
    user_id = message.from_user.id

    if user_id in test_sessions:
        await message.answer("Вы уже проходите тест! Завершите его или начните заново командой /cancel")
        return

    await message.answer("Генерирую тест... Это займёт пару секунд.")

    try:
        response = client.chat.completions.create(
            model="qwen/qwen3-32b",
            messages=[
                {"role": "system", "content": "You are an English teacher creating a level placement test (A1-C1)."},
                {"role": "user", "content": """Create exactly 5 multiple-choice questions to test English level (A1 to C1).
                Return ONLY valid JSON in this exact format:
                {
                    "questions": [
                        {
                            "question": "Question text here without options?",
                            "options": ["A) option1", "B) option2", "C) option3", "D) option4"],
                            "correct_answer": "A",
                            "explanation": "Brief explanation without markdown symbols",
                            "level_tested": "A2"
                        }
                    ]
                }
                Questions difficulty: Q1=A1, Q2=A2, Q3=B1, Q4=B2, Q5=C1."""}
            ],
            response_format={"type": "json_object"}
        )

        data = json.loads(response.choices[0].message.content)
        questions = data["questions"]

        test_sessions[user_id] = {
            "questions": questions,
            "current_index": 0,
            "user_answers": [],
            "started": True
        }
        await ask_question(message, user_id)

    except Exception as e:
        await message.answer(f"Ошибка: {e}")
        logging.error(f"Test error: {e}")
        if user_id in test_sessions:
            del test_sessions[user_id]


async def ask_question(message: types.Message, user_id: int):
    session = test_sessions[user_id]
    q_index = session["current_index"]
    question = session["questions"][q_index]

    text = f"❓ Question {q_index + 1}/5 (Level: {question['level_tested']}):\n\n"
    text += escape_markdown(question["question"]) + "\n\n"
    text += "\n".join(question["options"])
    text += "\n\n_Отправьте букву ответа (A, B, C или D)_"
    await message.answer(text, parse_mode="Markdown")


@dp.message(InTestFilter())
async def handle_test_answer(message: types.Message):
    user_id = message.from_user.id
    user_text = message.text.strip().upper()

    session = test_sessions[user_id]
    questions = session["questions"]
    q_index = session["current_index"]
    current_question = questions[q_index]

    if user_text not in ["A", "B", "C", "D"]:
        await message.answer("Пожалуйста, отправьте только букву: A, B, C или D")
        return

    is_correct = user_text == current_question["correct_answer"]
    session["user_answers"].append({
        "question": current_question["question"],
        "user_answer": user_text,
        "correct_answer": current_question["correct_answer"],
        "is_correct": is_correct
    })

    if q_index < len(questions) - 1:
        session["current_index"] += 1
        await ask_question(message, user_id)
    else:
        await finish_test(message, user_id)


async def finish_test(message: types.Message, user_id: int):
    session = test_sessions[user_id]
    answers = session["user_answers"]
    questions = session["questions"]

    correct_count = sum(1 for a in answers if a["is_correct"])
    score = correct_count / len(answers) * 100

    if correct_count >= 5:
        level, level_full = "C1", "C1 (Advanced)"
    elif correct_count >= 4:
        level, level_full = "B2", "B2 (Upper-Intermediate)"
    elif correct_count >= 3:
        level, level_full = "B1", "B1 (Intermediate)"
    elif correct_count >= 2:
        level, level_full = "A2", "A2 (Elementary)"
    else:
        level, level_full = "A1", "A1 (Beginner)"

    update_user_level(user_id, level)

    result_text = f"🎯 Тест завершён!\n\n✅ Правильных ответов: {correct_count}/5\n📊 Результат: {score:.0f}%\n🏆 Ваш уровень: {level_full}\n\n📝 Разбор:\n"
    for i, ans in enumerate(answers, 1):
        status = "✅" if ans["is_correct"] else "❌"
        result_text += f"{i}. {status} Ваш ответ: {ans['user_answer']} | Правильный: {ans['correct_answer']}\n"
        result_text += f"   💡 {escape_markdown(questions[i - 1]['explanation'])}\n\n"

    await message.answer(result_text, parse_mode="Markdown")
    del test_sessions[user_id]


@dp.message(Command("cancel"))
async def cancel_test(message: types.Message):
    user_id = message.from_user.id
    if user_id in test_sessions:
        del test_sessions[user_id]
        await message.answer("❌ Тест отменен. Начните заново командой /test")
    elif user_id in comprehension_sessions:
        del comprehension_sessions[user_id]
        await message.answer("❌ Проверка понимания отменена.")
    elif user_id in vocab_quiz_sessions:
        del vocab_quiz_sessions[user_id]
        await message.answer("❌ Тест по словарю отменен.")
    elif user_id in vocab_task_states:
        del vocab_task_states[user_id]
        await message.answer("❌ Тест по словарю отменен.")
    else:
        await message.answer("Вы не проходите тест сейчас.")


@dp.message(Command("start"))
async def start_command(message: types.Message):
    user_id = message.from_user.id
    print(user_id)
    add_user(user_id, message.from_user.username)

    welcome_text = (
        f"Привет, {message.from_user.first_name}!\n\n"
        "Я — бот для практики английского языка.\n"
        "Вот что я умею:\n\n"
        "📝 /write_text [тема] [уровень] — сгенерировать текст для чтения.\n"
        "   Пример: /write_text путешествия B1.\n"
        "   Если не указать тему или уровень — я выберу сам.\n\n"
        "🧠 /comprehension — проверить понимание последнего текста.\n"
        "📊 /test — пройти короткий тест на определение уровня.\n"
        "📚 /vocabtest — тест по словам из Вашего словаря.\n"
        "📚 /vocabtask - упражнения по словам из Вашего словаря"
        "🗂️ /vocabmanage — управлять Вашим словарём.\n\n"
        "💡 Совет: Просто напишите любое английское слово — я покажу перевод и примеры."
    )
    await message.answer(welcome_text, parse_mode="Markdown")


@dp.message(Command("help"), Command("commands"))
async def help_command(message: types.Message):
    help_text = (
        "📚 Доступные команды:\n\n"
        "/start — приветствие и инструкция.\n"
        "/write_text [тема] [уровень] — текст для практики чтения.\n"
        "/comprehension — вопросы по последнему тексту.\n"
        "/test — тест на определение уровня.\n"
        "/vocabtest — тест по словам из вашего словаря.\n"
        "/vocabmanage — управлять вашим словарём.\n"
        "/cancel — отменить текущий тест.\n"
        "💬 Любое английское слово — перевод и примеры."
    )
    await message.answer(help_text, parse_mode="Markdown")


@dp.message(Command("comprehension"))
async def start_comprehension(message: types.Message):
    user_id = message.from_user.id

    if user_id in comprehension_sessions:
        await message.answer("Вы уже проходите проверку понимания. Завершите её или начните заново.")
        return

    text_data = get_last_text(user_id)
    if not text_data:
        await message.answer("⚠️ Сначала сгенерируйте текст командой /write_text, чтобы проверить понимание.")
        return

    await message.answer("🔄 Генерирую вопросы по тексту...")

    try:
        response = client.chat.completions.create(
            model="qwen/qwen3-32b",
            messages=[
                {"role": "system", "content": "You are an English teacher creating comprehension questions."},
                {"role": "user",
                 "content": f"""Based on this English text (level: {text_data['level']}, topic: {text_data['topic']}), create exactly 5 multiple-choice questions to check understanding.

Text:
{text_data['content'][:2500]}

Return ONLY valid JSON in this exact format:
{{
    "questions": [
        {{
            "type": "comprehension",
            "question": "Question text?",
            "options": ["A) ...", "B) ...", "C) ...", "D) ..."],
            "correct_answer": "A",
            "explanation": "Brief explanation without markdown symbols"
        }}
    ]
}}

Requirements:
- Questions 1-3: comprehension (what happened, who did what, main idea)
- Questions 4-5: grammar/vocabulary from text
- All questions must be based on the provided text
- Difficulty should match text level: {text_data['level']}"""}
            ],
            response_format={"type": "json_object"}
        )

        data = json.loads(response.choices[0].message.content)
        questions = data["questions"]

        comprehension_sessions[user_id] = {
            "questions": questions,
            "current_index": 0,
            "user_answers": [],
            "started": True
        }
        await ask_comprehension_question(message, user_id)

    except Exception as e:
        await message.answer(f"❌ Ошибка генерации вопросов: {e}")
        logging.error(f"Comprehension error: {e}")
        if user_id in comprehension_sessions:
            del comprehension_sessions[user_id]


async def ask_comprehension_question(message: types.Message, user_id: int):
    session = comprehension_sessions[user_id]
    q_index = session["current_index"]
    question = session["questions"][q_index]

    text = f"📖 Question {q_index + 1}/5:\n\n"
    text += escape_markdown(question["question"]) + "\n\n"
    text += "\n".join(question["options"])
    text += "\n\n_Отправьте букву ответа (A, B, C или D)_"
    await message.answer(text, parse_mode="Markdown")


@dp.message(InComprehensionFilter())
async def handle_comprehension_answer(message: types.Message):
    user_id = message.from_user.id
    user_text = message.text.strip().upper()

    session = comprehension_sessions[user_id]
    questions = session["questions"]
    q_index = session["current_index"]
    current_question = questions[q_index]

    if user_text not in ["A", "B", "C", "D"]:
        await message.answer("⚠️ Пожалуйста, отправьте только букву: A, B, C или D")
        return

    is_correct = user_text == current_question["correct_answer"]
    session["user_answers"].append({
        "question": current_question["question"],
        "user_answer": user_text,
        "correct_answer": current_question["correct_answer"],
        "is_correct": is_correct
    })

    if q_index < len(questions) - 1:
        session["current_index"] += 1
        await ask_comprehension_question(message, user_id)
    else:
        await finish_comprehension(message, user_id)


async def finish_comprehension(message: types.Message, user_id: int):
    session = comprehension_sessions[user_id]
    answers = session["user_answers"]
    questions = session["questions"]

    correct_count = sum(1 for a in answers if a["is_correct"])
    score = correct_count / len(answers) * 100

    result_text = f"🎯 Проверка завершена!\n\n✅ Правильных ответов: {correct_count}/5\n📊 Результат: {score:.0f}%\n\n📝 Разбор:\n"
    for i, ans in enumerate(answers, 1):
        status = "✅" if ans["is_correct"] else "❌"
        result_text += f"{i}. {status} Ваш ответ: {ans['user_answer']} | Правильный: {ans['correct_answer']}\n"
        result_text += f"   💡 {escape_markdown(questions[i - 1]['explanation'])}\n\n"

    if score >= 80:
        result_text += "🌟 Отлично! Вы хорошо поняли текст."
    elif score >= 60:
        result_text += "👍 Хорошо, но есть над чем поработать."
    else:
        result_text += "📚 Стоит перечитать текст и попробовать ещё раз."

    await message.answer(result_text, parse_mode="Markdown")
    del comprehension_sessions[user_id]


@dp.message(Command("vocabtest"))
async def start_vocab_quiz(message: types.Message):
    user_id = message.from_user.id

    if user_id in vocab_quiz_sessions:
        await message.answer("Вы уже проходите тест по словарю. Завершите его или начните заново.")
        return

    words = get_user_words(user_id)
    if not words:
        await message.answer(
            "📭 Ваш словарь пуст. Добавьте слова: просто напишите любое английское слово или используйте /vocab_manage.")
        return

    await message.answer(f"🔄 Генерирую тест по {len(words)} словам из вашего словаря...")

    try:
        #word_list = [w['word'] for w in words[:10]]
        response = client.chat.completions.create(
            model="qwen/qwen3-32b",
            messages=[
                {"role": "system", "content": "You are an English teacher creating a vocabulary quiz."},
                {"role": "user", "content": f"""Create exactly 5 vocabulary questions based on these English words:
{json.dumps(words, ensure_ascii=False)}

Return ONLY valid JSON in this exact format:
{{
    "questions": [
        {{
            "word": ...,
            "correct_translation": "translation"
        }}
    ]
}}

Requirements:
 -Use only words from the provided list.
-The word "JSON" must be respected in the output format.
-Each question must ask for a translation (either EN to RU or RU to EN).
-No preamble or explanation, only valid JSON."""}
            ],
            response_format={"type": "json_object"}
        )

        data = json.loads(response.choices[0].message.content)
        questions = data["questions"]

        print(data)

        vocab_quiz_sessions[user_id] = {
            "questions": questions,
            "current_index": 0,
            "user_answers": [],
            "started": True
        }
        await ask_vocab_question(message, user_id)

    except Exception as e:
        #await message.answer(f"❌ Ошибка генерации теста: {e}. Попробуйте перезапустить тест.")
        await message.answer(f"❌ Ошибка генерации теста. Попробуйте перезапустить тест.")
        logging.error(f"Vocab quiz error: {e}")
        if user_id in vocab_quiz_sessions:
            del vocab_quiz_sessions[user_id]


async def ask_vocab_question(message: types.Message, user_id: int, state=0):
    if state == 0:
        session = vocab_quiz_sessions[user_id]
        q_index = session["current_index"]
        question = session["questions"][q_index]

        text = f"📚 Вопрос {q_index + 1}/5:\n\n"
        text += f"Переведите слово: **{escape_markdown(question['word'])}**\n\n"
        text += "Отправьте перевод"
        print(text)
        await message.answer(text, parse_mode="Markdown")
    if state == 1:
        session = vocab_task_states[user_id]
        q_index = session["current_index"]
        question = session["questions"][q_index]
        text = f"Задание {q_index + 1}/5: Какое слово пропущено\n\n"
        text += escape_markdown(question["word_to_translate"])[:-2] + ".\n\n"
        text += "\n".join(question["options"])
        text += "\n\n_Отправьте букву ответа (A, B, C или D)_"
        await message.answer(text, parse_mode="Markdown")

    if state == 2:
        session = vocab_task_states[user_id]
        q_index = session["current_index"]
        question = session["questions"][q_index]
        text = f"Задание {q_index + 1}/5: Выберете правильный перевод слова\n\n"
        text += escape_markdown(question["word_to_translate"]) + "\n\n"
        text += "\n".join(question["options"])
        text += "\n\n_Отправьте букву ответа (A, B, C или D)_"
        await message.answer(text, parse_mode="Markdown")



@dp.message(InVocabQuizFilter())
async def handle_vocab_quiz_answer(message: types.Message):
    user_id = message.from_user.id
    user_text = message.text.strip()

    session = vocab_quiz_sessions[user_id]
    questions = session["questions"]
    q_index = session["current_index"]
    current_question = questions[q_index]

    correct = current_question["correct_translation"].strip().lower()
    user_answer = user_text.strip().lower()
    is_correct = correct == user_answer or correct in user_answer or user_answer in correct

    session["user_answers"].append({
        "word": current_question["word"],
        "user_answer": user_text,
        "correct_answer": current_question["correct_translation"],
        "is_correct": is_correct
    })

    feedback = "✅ Верно!" if is_correct else f"❌ Правильно: {current_question['correct_translation']}"
    await message.answer(feedback)

    if q_index < len(questions) - 1:
        session["current_index"] += 1
        await ask_vocab_question(message, user_id)
    else:
        await finish_vocab_quiz(message, user_id)


async def finish_vocab_quiz(message: types.Message, user_id: int):
    session = vocab_quiz_sessions[user_id]
    answers = session["user_answers"]

    correct_count = sum(1 for a in answers if a["is_correct"])
    score = correct_count / len(answers) * 100

    result_text = f"🎯 Тест по словарю завершён!\n\n✅ Правильных ответов: {correct_count}/5\n📊 Результат: {score:.0f}%\n\n📝 Разбор:\n"
    for i, ans in enumerate(answers, 1):
        status = "✅" if ans["is_correct"] else "❌"
        result_text += f"{i}. {status} {ans['word']}: ваш ответ — {ans['user_answer']}, правильный — {ans['correct_answer']}\n"

    if score >= 80:
        result_text += "\n🌟 Отлично! Вы хорошо знаете эти слова."
    elif score >= 60:
        result_text += "\n👍 Хорошо, но стоит повторить сложные слова."
    else:
        result_text += "\n📚 Рекомендую повторить эти слова ещё раз."

    await message.answer(result_text, parse_mode="Markdown")
    del vocab_quiz_sessions[user_id]


@dp.message(Command("vocabmanage"))
async def start_vocab_manage(message: types.Message):
    user_id = message.from_user.id
    words = get_user_words(user_id)
    print(words)

    if not words:
        await message.answer(
            "📭 Ваш словарь пуст.\n\n💡 Просто напишите любое английское слово — я покажу перевод и примеры, а потом вы сможете добавить его в словарь.\n\nИли сгенерируйте текст: /write_text [тема] [уровень]")
        return

    vocab_manage_states[user_id] = {"active": True, "action": None, "words": words, "page": 0}

    await show_vocab_page(message, user_id)


async def show_vocab_page(message: types.Message, user_id: int):
    state = vocab_manage_states.get(user_id)
    if not state:
        return

    words = state["words"]
    page = state["page"]
    items_per_page = 30
    total_pages = (len(words) + items_per_page - 1) // items_per_page
    start_idx = page * items_per_page
    end_idx = min(start_idx + items_per_page, len(words))
    current_words = words[start_idx:end_idx]

    text = "📚 Ваш словарь:\n\n"
    for i, w in enumerate(current_words, start_idx + 1):
        text += f"{i}. **{w['word']}** — {w['translation']}\n"

    if total_pages > 1:
        text += f"\n📄 Страница {page + 1} из {total_pages}"
        if page < total_pages - 1:
            text += "\n\nНапишите **дальше** для просмотра следующих слов"

    text += "\n\nЧто вы хотите сделать?\n• Напишите **удалить** — чтобы убрать слово\n• Напишите **добавить** — чтобы добавить новое слово\n• Напишите **выход** — чтобы завершить"
    print(vocab_manage_states)
    await message.answer(text, parse_mode="Markdown")

@dp.message(InVocabManageFilter())
async def handle_vocab_manage_input(message: types.Message):
    print(vocab_manage_states)
    user_id = message.from_user.id
    user_text_lower = message.text.lower().strip()
    state = vocab_manage_states.get(user_id)
    #if not state:
        #return

    #user_text_lower = user_text.lower().strip()

    print(user_text_lower)

    if user_text_lower == "выход":
        del vocab_manage_states[user_id]
        await message.answer("✅ Управление словарём завершено.")
        return

    if user_text_lower == "дальше":
        words = state["words"]
        items_per_page = 30
        total_pages = (len(words) + items_per_page - 1) // items_per_page
        if state["page"] < total_pages - 1:
            state["page"] += 1
            await show_vocab_page(message, user_id)
        else:
            await message.answer("Это последняя страница.")
        return

    if state["action"] is None:
        if user_text_lower in ["удалить", "убрать", "delete"]:
            state["action"] = "delete"
            await message.answer("✍️ Напишите слово, которое хотите удалить из словаря:")
        elif user_text_lower in ["добавить", "добавь", "add"]:
            state["action"] = "add"
            await message.answer("✍️ Напишите слово на английском, которое хотите добавить:")
        else:
            await message.answer(" Не удалось распознать команду. Напишите **удалить**, **добавить**, **дальше** или **выход**.", parse_mode="Markdown")
        return

    if state["action"] == "delete":
        word_to_delete = message.text.strip()
        conn = None
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM saved_words WHERE user_id = %s AND word ILIKE %s", (user_id, word_to_delete))
            conn.commit()
            deleted = cursor.rowcount
            cursor.close()
            if deleted > 0:
                await message.answer(f"✅ Слово '{word_to_delete}' удалено из словаря.")
                words = get_user_words(user_id)
                state["words"] = words
                state["page"] = 0
                if words:
                    await show_vocab_page(message, user_id)
                else:
                    await message.answer("📭 Ваш словарь теперь пуст.")
                    del vocab_manage_states[user_id]
            else:
                await message.answer(f"⚠️ Слово '{word_to_delete}' не найдено в вашем словаре.")
                await show_vocab_page(message, user_id)
        except Exception as e:
            await message.answer(f"❌ Ошибка при удалении: {e}")
            logging.error(f"Delete word error: {e}")
        finally:
            if conn:
                conn.close()
        state["action"] = None

    elif state["action"] == "add":
        word_to_add = message.text.strip()
        await message.answer(f"🔄 Ищу перевод для '{word_to_add}'...")
        try:
            data = await handle_translate_word(client, {"word": word_to_add})
            translation = data.get("translation", "перевод не найден")
            save_word(user_id, word_to_add, translation)
            await message.answer(f"✅ Добавил '{word_to_add}' в словарь.\n📖 {translation}")
            words = get_user_words(user_id)
            state["words"] = words
            state["page"] = 0
            if words:
                await show_vocab_page(message, user_id)
            else:
                del vocab_manage_states[user_id]
        except Exception as e:
            await message.answer(f"❌ Ошибка при добавлении: {e}")
            logging.error(f"Add word error: {e}")
            await show_vocab_page(message, user_id)
        state["action"] = None


def set_last_translated_word(user_id: int, word: str, translation: str, examples: list = None):
    _last_translated[user_id] = {"word": word, "translation": translation, "examples": examples or []}


def get_last_translated_word(user_id: int):
    return _last_translated.get(user_id)


def clear_last_translated_word(user_id: int):
    if user_id in _last_translated:
        del _last_translated[user_id]


async def handle_write_text(client: Groq, args: dict, user_id: int = None) -> str:
    completion = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[{
            "role": "user",
            "content": f"Сгенерируй текст на английском языке для практики чтения, уровень {args['level']}, на тему {args['topic']} примерно 300 слов. В конце текста добавь: Если столкнулся с неизвестным для тебя словом - напиши мне, я подскажу, как его правильно использовать. Если хочешь проверить уровень понимания текста - нажми /comprehension"
        }]
    )
    text = completion.choices[0].message.content
    if user_id is not None:
        save_generated_text(user_id, text, args["level"], args["topic"])
    return text


async def handle_translate_word(client: Groq, args: dict, user_id: int = None) -> dict:
    completion = client.chat.completions.create(
        model="qwen/qwen3-32b",
        messages=[
            {"role": "system", "content": "You are a translation assistant. Return ONLY valid JSON."},
            {"role": "user", "content": f"""Translate the English word '{args['word']}' to Russian.
            Return JSON with:
            - 'word': the word in the lemma
            - 'translation': main Russian translation (string)
            - 'examples': array of 2 objects, each with 'en' and 'ru' keys

            Example format:
            {{
              "word": "the word in the lemma"
              "translation": "перевод",
              "examples": [
                {{"en": "Example sentence", "ru": "Перевод примера"}},
                {{"en": "Another example", "ru": "Ещё один перевод"}}
              ]
            }}"""}
        ],
        response_format={"type": "json_object"}
    )
    return json.loads(completion.choices[0].message.content)


def clean_llm_output(text: str) -> str:
    return re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()


def is_single_english_word(text: str) -> bool:
    text = text.strip()
    if not re.match(r"^[A-Za-z'-]+$", text):
        return False
    if len(text) > 30:
        return False
    if text.startswith('/'):
        return False
    return True



@dp.message(Command("vocabtask"))
async def start_vocab_task(message: types.Message):
    user_id = message.from_user.id
    user_text = message.text.strip().upper()

    if user_id in vocab_task_states:
        await message.answer("Вы уже проходите тест по словарю. Завершите его или начните заново.")
        return

    words = get_user_words(user_id)
    if not words:
        await message.answer(
            "📭 Ваш словарь пуст. Добавьте слова: просто напишите любое английское слово или используйте /vocab_manage.")
        return

    choise_text = (
        "Выберите тип заданий: \n"
        "1) Вставить пропущенное слово в предложении\n"
        "2) Решить тест с выбором правильного перевода слова\n"
        "3) Составить предложение с изучаемым словом\n"
        "В качестве ответа укажите номер задания"

    )

    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="1"), KeyboardButton(text="2"), KeyboardButton(text="3")]
        ],
        resize_keyboard=True
    )

    choise_filter[user_id] = {'status': True}





    await message.answer(choise_text, reply_markup=kb)





@dp.message(InChoiseFilter())
async def handle_choice(message: types.Message):
    user_id = message.from_user.id

    del choise_filter[user_id]

    if message.text in ["1", "2", "3"]:
        vocab_task_number[user_id] = message.text


    if vocab_task_number[user_id] == '1':
        await create_task_1(message, user_id)
    elif vocab_task_number[user_id] == '2':
        await create_task_2(message, user_id)
    elif vocab_task_number[user_id] == '3':
        await create_task_3(message, user_id)



async def create_task_1(message: types.Message, user_id: int):
    words = get_user_words(user_id)
    if not words:
        await message.answer(
            "📭 Ваш словарь пуст. Добавьте слова: просто напишите любое английское слово или используйте /vocab_manage.")
        return

    await message.answer(f"🔄 Генерирую задание по {len(words)} словам из вашего словаря...")

    try:
        # word_list = [w['word'] for w in words[:10]]
        response = client.chat.completions.create(
            model="qwen/qwen3-32b",
            messages=[
                {"role": "system", "content": "You are an English teacher creating a vocabulary quiz.."},
                {"role": "user", "content": f"""Create exactly 5 vocabulary tasks based on these English words:
    {json.dumps(words, ensure_ascii=False)} The task is to give a sentence with a missing word and 4 possible answers. The user needs to select the option with the missing word.

    Return ONLY valid JSON in this exact structure:
{{
    "questions": [
        {{
            "word_to_translate": "I usually ___ coffee in the morning.",
            "options": ["A) drink", "B) eat", "C) sleep", "D) run"],
            "correct_answer": "A"
        }}
    ]
}}

    Requirements:
    - For missing words use only words from the provided list
    - Sentence should be in English
    -Try to make correct answers under different letters.
    -Options should be DIFFERENT words.
    - No hints, no examples"""}
            ],
            response_format={"type": "json_object"}
        )

        data = json.loads(response.choices[0].message.content)
        questions = data["questions"]

        print(questions)

        vocab_task_states[user_id] = {
            "questions": questions,
            "current_index": 0,
            "user_answers": [],
            "started": True
        }
        await ask_vocab_question(message, user_id, 1)

    except Exception as e:
        await message.answer(f"❌ Ошибка генерации теста. Попробуйте перезапустить тест.")
        logging.error(f"Vocab quiz error: {e}")
        if user_id in vocab_task_states:
            del vocab_task_states[user_id]


async def create_task_2(message: types.Message, user_id: int):
    words = get_user_words(user_id)
    if not words:
        await message.answer(
            "📭 Ваш словарь пуст. Добавьте слова: просто напишите любое английское слово или используйте /vocab_manage.")
        return

    await message.answer(f"🔄 Генерирую задание по {len(words)} словам из вашего словаря...")

    try:
        response = client.chat.completions.create(
            model="groq/compound",
            messages=[
                {
                    "role": "system",
                    "content": "You are an English teacher. You always respond in JSON format."
                },
                {
                    "role": "user",
                    "content": f"""Create exactly 5 vocabulary tasks based on these words: {json.dumps(words, ensure_ascii=False)}. The task: Provide one word from the list (in English or Russian) and 4 translation options in the opposite language.

            Return ONLY a valid JSON object in this exact format:
            {{
                "questions": [
                    {{
                        "word_to_translate": "Word to translate",
                        "options": ["A) Option1", "B) Option2", "C) Option3", "D) Option4"],
                        "correct_answer": "A"
                    }}
                ]
            }}

            Requirements:
            - the output MUST be a valid JSON.
            - use only words from the provided list.
            - mix English-to-Russian and Russian-to-English questions.
            - distribute correct answers across different letters (A, B, C, D).
            - no preamble, no conversational text."""
                }
            ],
            response_format={"type": "json_object"}
        )

        print(response.choices[0].message.content)
        data = json.loads(response.choices[0].message.content)
        questions = data["questions"]

        print(data)

        vocab_task_states[user_id] = {
            "questions": questions,
            "current_index": 0,
            "user_answers": [],
            "started": True
        }
        await ask_vocab_question(message, user_id, 2)

    except Exception as e:
        await message.answer(f"❌ Ошибка генерации теста. Попробуйте перезапустить тест.")
        logging.error(f"Vocab quiz error: {e}")
        if user_id in vocab_task_states:
            del vocab_task_states[user_id]

async def create_task_3(message: types.Message, user_id: int):
    words = get_user_words(user_id)
    if not words:
        await message.answer(
            "📭 Ваш словарь пуст. Добавьте слова: просто напишите любое английское слово или используйте /vocab_manage.")
        return
    word_list = [w['word'] for w in words]
    choise_word = random.choice(word_list)
    est_task_states[user_id] = {"word": choise_word, "started": True}


    await message.answer(f"Составь предложение, используя слово {choise_word} и отправь мне на проверку.")

@dp.message(InEstimateTaskFilter())
async def evaluate_sentense(message: types.Message):
    user_id = message.from_user.id
    user_text = message.text.strip()

    word = est_task_states[user_id]["word"]
    print(word)

    await message.answer(f"Оцениваю твой ответ.")

    try:
        response = client.chat.completions.create(
            model="qwen/qwen3-32b",
            messages=[
                {"role": "system", "content": "You are an English teacher evaluating student's sentense with the specified word."},
                {"role": "user", "content": f"""Evaluate the sentense '{user_text}' made by the user with the word {word}. Evaluate according to the following criteria:
                 1) the presence of a given word and its use in the correct context
                  2) the absence of grammatical and lexical mistakes
                   3) the complexity of the sentence, the variety of grammar and vocabulary.
                    For each item, give a score from 0 to 5 and explonation.
                

    Return ONLY valid JSON in this exact format:
    {{
        "estimate": [
            {{
                "word": "estimation (for example 5/5 or 2/5) for point 1 and explonation",
                "mistakes": "estimation (for example 5/5 or 2/5) for point 2 and explonation",
                "complexity": "estimation (for example 5/5 or 2/5) for point 3 and explonation"
            }}
        ]
    }}
    Requirements:
    - Write explonations in Russian

   """}
            ],
            response_format={"type": "json_object"}
        )

        data = json.loads(response.choices[0].message.content)
        questions = data["estimate"]
        print(questions)

        await message.answer(questions[0]['word'])
        await message.answer(questions[0]['mistakes'])
        await message.answer(questions[0]['complexity'])
        del est_task_states[user_id]

        #await ask_vocab_question(message, user_id, 2)

    except Exception as e:
        await message.answer(f"❌ Ошибка генерации теста. Попробуйте перезапустить тест.")
        logging.error(f"Vocab quiz error: {e}")
        if user_id in est_task_states:
            del est_task_states[user_id]


@dp.message(InVocabTaskFilter())
async def handle_vocab_task_answer(message: types.Message):
    user_id = message.from_user.id
    user_text = message.text.strip()

    session = vocab_task_states[user_id]
    questions = session["questions"]
    q_index = session["current_index"]
    current_question = questions[q_index]

    if user_text not in ["A", "B", "C", "D"]:
        await message.answer("Пожалуйста, отправьте только букву: A, B, C или D")
        return


    correct = current_question["correct_answer"].strip().lower()
    user_answer = user_text.strip().lower()
    is_correct = correct == user_answer or correct in user_answer or user_answer in correct

    session["user_answers"].append({
        "sentence": current_question["word_to_translate"],
        "user_answer": user_text,
        "correct_answer": current_question["correct_answer"],
        "is_correct": is_correct
    })

    feedback = "✅ Верно!" if is_correct else f"❌ Правильно: {current_question['correct_answer']}"
    await message.answer(feedback)

    if q_index < len(questions) - 1:
        session["current_index"] += 1
        await ask_vocab_question(message, user_id, int(vocab_task_number[user_id]))
    else:
        await finish_vocab_task(message, user_id)





async def finish_vocab_task(message: types.Message, user_id: int):
    session = vocab_task_states[user_id]
    answers = session["user_answers"]

    correct_count = sum(1 for a in answers if a["is_correct"])
    score = correct_count / len(answers) * 100


    result_text = f"Тест по словарю завершён!\n\n✅ Правильных ответов: {correct_count}/5\n📊 Результат: {score:.0f}%\n\n📝 Разбор:\n"
    for i, ans in enumerate(answers, 1):
        if vocab_task_number[user_id] == '1':
            sentense =  escape_markdown(ans['sentence'])[:-2]
        elif vocab_task_number[user_id] == '2':
            sentense = escape_markdown(ans['sentence'])
        print(ans["is_correct"], ans['sentence'], ans['user_answer'], ans['correct_answer'])
        status = "✅" if ans["is_correct"] else "❌"
        result_text += f"{i}. {status} {sentense}: ваш ответ — {ans['user_answer']}, правильный — {ans['correct_answer']}\n"

    if score >= 80:
        result_text += "\n Отлично! Вы хорошо знаете эти слова."
    elif score >= 60:
        result_text += "\n Хорошо, но стоит повторить сложные слова."
    else:
        result_text += "\nРекомендую повторить эти слова ещё раз."

    await message.answer(result_text, parse_mode="Markdown")
    del vocab_task_states[user_id]

@dp.message()
async def handle_message(message: types.Message):
    user_text = message.text
    user_id = message.from_user.id

    print(get_user_words(user_id))

    if user_id in test_sessions and test_sessions[user_id].get("started"):
        return
    if user_id in comprehension_sessions and comprehension_sessions[user_id].get("started"):
        return
    if user_id in vocab_quiz_sessions and vocab_quiz_sessions[user_id].get("started"):
        return
    if user_id in vocab_manage_states and vocab_manage_states[user_id].get("active"):
        #await handle_vocab_manage_input(message, user_id, user_text)
        return
    if user_id in vocab_task_states and vocab_task_states[user_id].get("started"):
        return

    user_text_lower = user_text.lower().strip()
    if user_text_lower in ["да", "добавь", "добавить", "хочу добавить", "сохрани", "yes"]:
        last_word = get_last_translated_word(user_id)
        if last_word:
            save_word(user_id, last_word["word"], last_word["translation"])
            await message.answer(f"✅ Слово **{last_word['word']}** добавлено в словарь.", parse_mode="Markdown")
            clear_last_translated_word(user_id)
            return

    if is_single_english_word(user_text):
        try:
            data = await handle_translate_word(client, {"word": user_text})
            translation = data.get("translation", "перевод не найден")
            examples = data.get("examples", [])

            output = f"📖 **{data.get("word", "слово не найдено")}** — {translation}"
            if examples:
                output += "\n\n💡 Примеры использования:"
                for ex in examples:
                    output += f"\n• {ex['en']}\n  _{ex['ru']}_"
            output += "\n\n_Хотите добавить это слово в словарь? Напишите «Да»._"

            if user_id is not None:
                set_last_translated_word(user_id, data.get("word", "слово не найдено"), translation, examples)

            await message.answer(output, parse_mode="Markdown")
            return
        except Exception as e:
            logging.error(f"Translation error: {e}")
            await message.answer("Не удалось получить перевод. Попробуйте позже.")
            return

    response = client.chat.completions.create(
        model="qwen/qwen3-32b",
        messages=[
            {"role": "system", "content": "Ты ассистент Telegram-бота по изучению английского языка"},
            {"role": "user", "content": user_text}
        ],
        tools=[
            {
                "type": "function",
                "function": {
                    "name": "write_text",
                    "description": "Generate an English text for reading practice",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "level": {"type": "string",
                                      "description": "Text difficulty level (A1, A2, B1, B2, C1, C2). If not specified, use B1."},
                            "topic": {"type": "string",
                                      "description": "Topic for the text. If not specified, choose a general topic."}
                        },
                        "required": ["level", "topic"]
                    }
                }
            }
        ]
    )

    reply_message = response.choices[0].message

    if reply_message.tool_calls:
        tool_call = reply_message.tool_calls[0]
        function_name = tool_call.function.name
        args = json.loads(tool_call.function.arguments)

        if function_name == "write_text":
            output = await handle_write_text(client, args, user_id)
            await message.answer(output)
        else:
            completion = client.chat.completions.create(
                model="openai/gpt-oss-20b",
                messages=[{"role": "user", "content": user_text}]
            )
            await message.answer(completion.choices[0].message.content)
    else:
        await message.answer(reply_message.content)


async def main():
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())