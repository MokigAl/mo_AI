import asyncio
import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main


def test_image_generation_intent_recognizes_russian_and_english_commands():
    assert main.is_image_generation_request("Нарисуй космического кота")
    assert main.is_image_generation_request("Сгенерируй изображение ночного города")
    assert main.is_image_generation_request("Сделай картинку в стиле пиксель-арт")
    assert main.is_image_generation_request("Create an image of a glass castle")
    assert not main.is_image_generation_request("Объясни, как нарисовать кота")
    assert not main.is_image_generation_request("Сделай таблицу сравнения")


def test_image_prompt_requires_subject_when_missing():
    prompt, clarification = main.extract_image_generation_prompt("Нарисуй")
    assert prompt == ""
    assert "Что именно" in clarification


def test_image_prompt_asks_for_reference_for_personal_portrait():
    prompt, clarification = main.extract_image_generation_prompt("Нарисуй меня в образе космонавта")
    assert prompt == ""
    assert "фотографию" in clarification


def test_image_prompt_extracts_subject_and_accepts_reference_photo():
    prompt, clarification = main.extract_image_generation_prompt("Сгенерируй изображение ночного города")
    assert prompt == "ночного города"
    assert clarification == ""
    prompt, clarification = main.extract_image_generation_prompt("Нарисуй меня в образе космонавта", True)
    assert prompt == "меня в образе космонавта"
    assert clarification == ""


def test_image_aspect_ratio_follows_user_request():
    assert main.extract_image_aspect_ratio("Сделай горизонтальный баннер 16:9") == "16:9"
    assert main.extract_image_aspect_ratio("Вертикальные обои на телефон") == "9:16"
    assert main.extract_image_aspect_ratio("Нарисуй кота") == "1:1"


def test_gemini_image_response_parser_extracts_real_png_bytes():
    image = b"\x89PNG\r\n\x1a\n" + b"fake-image-payload"
    payload = {"candidates": [{"content": {"parts": [{
        "inlineData": {"mimeType": "image/png", "data": base64.b64encode(image).decode("ascii")}
    }]}}]}
    image_bytes, mime_type = main.parse_gemini_image_response(payload)
    assert image_bytes == image
    assert mime_type == "image/png"


def test_gemini_image_response_parser_reports_safety_blocks():
    import pytest
    with pytest.raises(main.ImageGenerationError, match="безопасности"):
        main.parse_gemini_image_response({"promptFeedback": {"blockReason": "SAFETY"}})


def test_gemini_image_response_parser_rejects_missing_image():
    import pytest
    with pytest.raises(main.ImageGenerationError, match="не вернул изображение"):
        main.parse_gemini_image_response({"candidates": [{"content": {"parts": [{"text": "No image"}]}}]})

def test_gemini_image_response_parser_reports_candidate_safety_finish_reason():
    import pytest
    with pytest.raises(main.ImageGenerationError, match="проверку безопасности"):
        main.parse_gemini_image_response({"candidates": [{"finishReason": "IMAGE_SAFETY", "content": {"parts": []}}]})


def test_generic_image_subject_prompts_for_clarification():
    prompt, clarification = main.extract_image_generation_prompt("Нарисуй что-нибудь красивое")
    assert prompt == ""
    assert "Что именно" in clarification



def test_task_guidance_activates_real_code_and_beginner_workflows():
    code = main.build_task_guidance_prompt("Помоги исправить ошибку в Python-коде")
    beginner = main.build_task_guidance_prompt("Объясни как для новичка, что такое API")
    assert "РАБОЧИЙ РЕЖИМ ПРОГРАММИРОВАНИЯ" in code
    assert "РЕЖИМ ОБЪЯСНЕНИЯ ДЛЯ НОВИЧКА" in beginner


def test_task_guidance_activates_comparison_and_deep_analysis():
    compare = main.build_task_guidance_prompt("Сравни плюсы и минусы двух вариантов")
    deep = main.build_task_guidance_prompt("Сделай глубокий анализ этого документа")
    assert "РЕЖИМ СРАВНЕНИЯ" in compare
    assert "ГЛУБОКИЙ АНАЛИЗ" in deep


def test_native_gemini_image_api_is_called_and_returns_image(monkeypatch):
    image = b"\x89PNG\r\n\x1a\n" + b"generated"
    response_payload = {"candidates": [{"content": {"parts": [{
        "inlineData": {"mimeType": "image/png", "data": base64.b64encode(image).decode("ascii")}
    }]}}]}
    captured = {}

    class FakeResponse:
        status_code = 200
        def json(self):
            return response_payload

    class FakeClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def post(self, url, headers, json):
            captured.update(url=url, headers=headers, body=json)
            return FakeResponse()

    monkeypatch.setattr(main, "ANNA_IMAGE_API_KEY", "test-image-key")
    monkeypatch.setattr(main.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    image_bytes, mime = asyncio.run(main.generate_image_with_gemini("a small purple dragon"))
    assert image_bytes == image
    assert mime == "image/png"
    assert captured["headers"]["x-goog-api-key"] == "test-image-key"
    assert "gemini-nano-banana-2.1:generateContent" in captured["url"]
    assert captured["body"]["generationConfig"]["responseModalities"] == ["TEXT", "IMAGE"]
