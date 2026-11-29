import hashlib
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).parent
STATIC = ROOT / "static"
DATA_DIR = Path(os.getenv("DATA_DIR", str(ROOT / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "moai.sqlite3"

MODEL_API_KEY = os.getenv("MODEL_API_KEY", "")
MODEL_BASE_URL = os.getenv("MODEL_BASE_URL", "https://api.groq.com/openai/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "openai/gpt-oss-20b")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() == "true"
SESSION_DAYS = 14
CHAT_RETENTION_DAYS = 30
password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)

app = FastAPI(title="moAI")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@contextmanager
def db():
    """Open one SQLite connection, commit on success, roll back on error, always close."""
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=20000")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db():
    with db() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          username TEXT NOT NULL COLLATE NOCASE UNIQUE,
          password_hash TEXT NOT NULL,
          created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          token_hash TEXT NOT NULL UNIQUE,
          expires_at INTEGER NOT NULL,
          created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chats (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          title TEXT NOT NULL DEFAULT 'Новый чат',
          created_at INTEGER NOT NULL,
          updated_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          role TEXT NOT NULL CHECK(role IN ('user','assistant')),
          content TEXT NOT NULL,
          created_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_sessions_token ON sessions(token_hash);
        CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at);
        CREATE INDEX IF NOT EXISTS idx_chats_user_updated ON chats(user_id, updated_at);
        CREATE INDEX IF NOT EXISTS idx_messages_chat_id ON messages(chat_id, id);
        """)
        now = int(time.time())
        con.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        cutoff = now - CHAT_RETENTION_DAYS * 86400
        con.execute("DELETE FROM chats WHERE updated_at < ?", (cutoff,))


init_db()


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=24)
    password: str = Field(min_length=8, max_length=128)


class ChatInput(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    chat_id: Optional[int] = None


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def current_user(request: Request):
    token = request.cookies.get("moai_session")
    if not token:
        raise HTTPException(status_code=401, detail="Войди в аккаунт.")
    with db() as con:
        row = con.execute(
            """SELECT u.id, u.username
               FROM sessions s JOIN users u ON u.id = s.user_id
               WHERE s.token_hash = ? AND s.expires_at > ?""",
            (token_digest(token), int(time.time())),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Сессия истекла. Войди снова.")
    return {"id": row["id"], "username": row["username"]}


def create_session(response: Response, user_id: int):
    raw_token = secrets.token_urlsafe(36)
    now = int(time.time())
    with db() as con:
        con.execute(
            """INSERT INTO sessions(user_id, token_hash, expires_at, created_at)
               VALUES (?, ?, ?, ?)""",
            (user_id, token_digest(raw_token), now + SESSION_DAYS * 86400, now),
        )
    response.set_cookie(
        key="moai_session",
        value=raw_token,
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
def status():
    return {"app": "moAI", "ready": bool(MODEL_API_KEY), "model": MODEL_NAME}


@app.post("/api/register")
def register(data: Credentials, response: Response):
    username = data.username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{3,24}", username):
        raise HTTPException(
            status_code=400,
            detail="Логин: 3–24 символа, только латинские буквы, цифры и _.",
        )
    password_hash = password_hasher.hash(data.password)
    try:
        with db() as con:
            cursor = con.execute(
                "INSERT INTO users(username, password_hash, created_at) VALUES (?, ?, ?)",
                (username, password_hash, int(time.time())),
            )
            user_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Этот логин уже занят.")
    create_session(response, user_id)
    return {"ok": True, "username": username}


@app.post("/api/login")
def login(data: Credentials, response: Response):
    with db() as con:
        row = con.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (data.username.strip(),),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль.")
    try:
        password_hasher.verify(row["password_hash"], data.password)
    except VerifyMismatchError:
        raise HTTPException(status_code=401, detail="Неверный логин или пароль.")
    if password_hasher.check_needs_rehash(row["password_hash"]):
        with db() as con:
            con.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (password_hasher.hash(data.password), row["id"]),
            )
    create_session(response, row["id"])
    return {"ok": True, "username": row["username"]}


@app.post("/api/logout")
def logout(request: Request, response: Response, user=Depends(current_user)):
    token = request.cookies.get("moai_session")
    if token:
        with db() as con:
            con.execute("DELETE FROM sessions WHERE token_hash = ?", (token_digest(token),))
    response.delete_cookie(
        key="moai_session", path="/", httponly=True,
        secure=COOKIE_SECURE, samesite="lax",
    )
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return user


@app.get("/api/chats")
def list_chats(user=Depends(current_user)):
    with db() as con:
        rows = con.execute(
            """SELECT id, title, created_at, updated_at FROM chats
               WHERE user_id = ? ORDER BY updated_at DESC""",
            (user["id"],),
        ).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/chats/{chat_id}")
def get_chat(chat_id: int, user=Depends(current_user)):
    with db() as con:
        chat_row = con.execute(
            "SELECT id, title FROM chats WHERE id = ? AND user_id = ?",
            (chat_id, user["id"]),
        ).fetchone()
        if chat_row is None:
            raise HTTPException(status_code=404, detail="Чат не найден.")
        messages = con.execute(
            """SELECT role, content, created_at FROM messages
               WHERE chat_id = ? AND user_id = ? ORDER BY id""",
            (chat_id, user["id"]),
        ).fetchall()
    return {"chat": dict(chat_row), "messages": [dict(message) for message in messages]}


@app.delete("/api/chats/{chat_id}")
def delete_chat(chat_id: int, user=Depends(current_user)):
    with db() as con:
        result = con.execute(
            "DELETE FROM chats WHERE id = ? AND user_id = ?",
            (chat_id, user["id"]),
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Чат не найден.")
    return {"ok": True}


@app.post("/api/chat")
async def chat(data: ChatInput, user=Depends(current_user)):
    if not MODEL_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Модель не подключена. Проверь MODEL_API_KEY в Render.",
        )

    now = int(time.time())
    with db() as con:
        if data.chat_id is None:
            cursor = con.execute(
                """INSERT INTO chats(user_id, title, created_at, updated_at)
                   VALUES (?, ?, ?, ?)""",
                (user["id"], data.message.strip()[:48] or "Новый чат", now, now),
            )
            chat_id = cursor.lastrowid
            history = []
        else:
            owned_chat = con.execute(
                "SELECT id FROM chats WHERE id = ? AND user_id = ?",
                (data.chat_id, user["id"]),
            ).fetchone()
            if owned_chat is None:
                raise HTTPException(status_code=404, detail="Чат не найден.")
            chat_id = data.chat_id
            history = con.execute(
                """SELECT role, content FROM messages
                   WHERE chat_id = ? AND user_id = ? ORDER BY id DESC LIMIT 16""",
                (chat_id, user["id"]),
            ).fetchall()
            history = list(reversed(history))

    messages = [{
        "role": "system",
        "content": (
            "Ты — moAI, самостоятельный ИИ-помощник. Отвечай по-русски, "
            "ясно и честно. Не утверждай, что выполнил действия, если не выполнил их."
        ),
    }]
    messages.extend(
        {"role": item["role"], "content": item["content"]} for item in history
    )
    messages.append({"role": "user", "content": data.message})

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=15.0)) as client:
            api_response = await client.post(
                MODEL_BASE_URL.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {MODEL_API_KEY}"},
                json={
                    "model": MODEL_NAME,
                    "messages": messages,
                    "temperature": 0.7,
                },
            )
            api_response.raise_for_status()
            payload = api_response.json()
            answer = payload["choices"][0]["message"]["content"]
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("Провайдер вернул пустой ответ.")
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Ошибка API модели: HTTP {exc.response.status_code}. Проверь ключ и модель.",
        )
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        raise HTTPException(
            status_code=502,
            detail="Не удалось получить корректный ответ от модели. Проверь настройки провайдера.",
        )

    # Save the user and assistant messages together only after a successful model response.
    saved_at = int(time.time())
    with db() as con:
        con.executemany(
            """INSERT INTO messages(chat_id, user_id, role, content, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (chat_id, user["id"], "user", data.message, saved_at),
                (chat_id, user["id"], "assistant", answer, saved_at),
            ],
        )
        con.execute(
            "UPDATE chats SET updated_at = ? WHERE id = ? AND user_id = ?",
            (saved_at, chat_id, user["id"]),
        )
    return {"answer": answer, "chat_id": chat_id}


@app.delete("/api/account")
def delete_account(
    request: Request,
    response: Response,
    user=Depends(current_user),
):
    token = request.cookies.get("moai_session")
    with db() as con:
        con.execute("DELETE FROM users WHERE id = ?", (user["id"],))
        # Sessions and chats/messages are removed by foreign-key cascades.
    response.delete_cookie(
        key="moai_session", path="/", httponly=True,
        secure=COOKIE_SECURE, samesite="lax",
    )
    return {"ok": True}
