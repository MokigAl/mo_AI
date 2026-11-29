import os
from pathlib import Path
from typing import Optional
import httpx
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = Path(__file__).parent
STATIC = ROOT / "static"
STATIC.mkdir(exist_ok=True)

app = FastAPI(title="MY AI Cloud")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

APP_PASSWORD = os.getenv("APP_PASSWORD", "")
MODEL_API_KEY = os.getenv("MODEL_API_KEY", "")
MODEL_BASE_URL = os.getenv("MODEL_BASE_URL", "https://api.groq.com/openai/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "llama-3.1-8b-instant")

class ChatRequest(BaseModel):
    message: str
    history: list[dict] = []

def authorize(authorization: Optional[str]):
    if not APP_PASSWORD:
        raise HTTPException(503, "Администратор ещё не настроил APP_PASSWORD в Render.")
    if authorization != f"Bearer {APP_PASSWORD}":
        raise HTTPException(401, "Неверный пароль.")

@app.get("/")
async def home():
    return FileResponse(STATIC / "index.html")

@app.get("/api/status")
async def status():
    return {"ready": bool(APP_PASSWORD and MODEL_API_KEY), "model": MODEL_NAME}

@app.post("/api/login")
async def login(data: dict):
    if not APP_PASSWORD:
        raise HTTPException(503, "Сначала настройте APP_PASSWORD в Render.")
    if data.get("password") != APP_PASSWORD:
        raise HTTPException(401, "Неверный пароль.")
    return {"ok": True}

@app.post("/api/chat")
async def chat(data: ChatRequest, authorization: Optional[str] = Header(default=None)):
    authorize(authorization)
    if not MODEL_API_KEY:
        raise HTTPException(503, "Не настроен MODEL_API_KEY в Render.")
    messages = [{"role": "system", "content": "Ты — MY AI, личный помощник. Отвечай по-русски, ясно и честно. Не утверждай, что выполнил действия, если не выполнил их."}]
    for item in data.history[-16:]:
        if item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
            messages.append({"role": item["role"], "content": item["content"][:8000]})
    messages.append({"role": "user", "content": data.message[:8000]})
    headers = {"Authorization": f"Bearer {MODEL_API_KEY}", "Content-Type": "application/json"}
    payload = {"model": MODEL_NAME, "messages": messages, "temperature": 0.7}
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(MODEL_BASE_URL.rstrip("/") + "/chat/completions", headers=headers, json=payload)
            response.raise_for_status()
            result = response.json()
        answer = result["choices"][0]["message"]["content"]
        return {"answer": answer}
    except httpx.HTTPStatusError as e:
        raise HTTPException(502, f"Ошибка модели: HTTP {e.response.status_code}. Проверь настройки модели и ключ.")
    except Exception:
        raise HTTPException(502, "Не удалось связаться с облачной моделью. Проверь настройки Render.")
