import psycopg2
from psycopg2.extras import RealDictCursor
import os
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    password = "1"
    try:
        conn = psycopg2.connect(
            host="localhost",
            port="5432",
            database="lang_bot_tg",
            user="postgres",
            password=password,
            sslmode="disable"
        )
        return conn
    except Exception as e:
        print(f"[DB ERROR] {e}")
        raise


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id BIGINT PRIMARY KEY,
            username VARCHAR(255),
            level VARCHAR(10) DEFAULT 'A2',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saved_words (
            id SERIAL PRIMARY KEY,
            user_id BIGINT REFERENCES users(user_id) ON DELETE CASCADE,
            word VARCHAR(255) NOT NULL,
            translation TEXT,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS generated_texts (
            id SERIAL PRIMARY KEY,
            user_id BIGINT REFERENCES users(user_id) ON DELETE CASCADE,
            content TEXT NOT NULL,
            level VARCHAR(10),
            topic VARCHAR(255),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS test_results (
            id SERIAL PRIMARY KEY,
            user_id BIGINT REFERENCES users(user_id) ON DELETE CASCADE,
            score INTEGER,
            level_result VARCHAR(10),
            taken_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    cursor.close()
    conn.close()


def add_user(user_id: int, username: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO users (user_id, username) VALUES (%s, %s) ON CONFLICT (user_id) DO NOTHING",
        (user_id, username)
    )
    conn.commit()
    cursor.close()
    conn.close()


def save_word(user_id: int, word: str, translation: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO saved_words (user_id, word, translation) 
        VALUES (%s, %s, %s)
        ON CONFLICT (user_id, word) 
        DO UPDATE SET translation = EXCLUDED.translation, added_at = NOW()
    """, (user_id, word, translation))
    conn.commit()
    cursor.close()
    conn.close()


def get_user_words(user_id: int):
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    cursor.execute(
        "SELECT word, translation FROM saved_words WHERE user_id = %s ORDER BY word",
        (user_id,)
    )
    words = cursor.fetchall()
    cursor.close()
    conn.close()
    return words


def save_generated_text(user_id: int, content: str, level: str, topic: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM generated_texts WHERE user_id = %s", (user_id,))
    cursor.execute(
        "INSERT INTO generated_texts (user_id, content, level, topic) VALUES (%s, %s, %s, %s)",
        (user_id, content, level, topic)
    )
    conn.commit()
    cursor.execute("SELECT id FROM generated_texts WHERE user_id = %s ORDER BY created_at DESC LIMIT 1", (user_id,))
    text_id = cursor.fetchone()[0]
    cursor.close()
    conn.close()
    return text_id


def get_last_text(user_id: int):
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    cursor.execute(
        "SELECT * FROM generated_texts WHERE user_id = %s ORDER BY created_at DESC LIMIT 1",
        (user_id,)
    )
    text = cursor.fetchone()
    cursor.close()
    conn.close()
    return text


def update_user_level(user_id: int, level: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE users SET level = %s WHERE user_id = %s",
        (level, user_id)
    )
    conn.commit()
    cursor.close()
    conn.close()


def get_user_level(user_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT level FROM users WHERE user_id = %s", (user_id,))
    result = cursor.fetchone()
    cursor.close()
    conn.close()
    return result[0] if result else "A2"