import asyncio

import httpx
import pytest

import main


def test_extract_message_urls_deduplicates_and_limits_five_links():
    message = (
        "Посмотри https://example.com/a, https://example.org/b. "
        "Ещё https://example.net/c; https://example.com/d?x=1! "
        "https://example.io/e и https://example.dev/f "
        "повтор https://example.com/a"
    )
    urls = main.extract_message_urls(message)
    assert urls == [
        "https://example.com/a",
        "https://example.org/b",
        "https://example.net/c",
        "https://example.com/d?x=1",
        "https://example.io/e",
    ]


def test_extract_message_urls_ignores_non_urls():
    assert main.extract_message_urls("Просто текст без ссылок") == []


def test_extract_context_urls_reuses_link_for_explicit_follow_up():
    history = [
        {"role": "user", "content": "Разбери https://example.com/article"},
        {"role": "assistant", "content": "Краткий пересказ страницы."},
    ]
    assert main.extract_context_urls("А какие выводы в этой статье?", history) == [
        "https://example.com/article"
    ]
    assert main.extract_context_urls("Привет, как дела?", history) == []


def test_page_metadata_parser_reads_title_and_description():
    parser = main.PageMetadataParser()
    parser.feed(
        '<html><head><title>Страница проекта</title>'
        '<meta name="description" content="Краткое описание">'
        '</head></html>'
    )
    assert parser.title == "Страница проекта"
    assert parser.description == "Краткое описание"


def test_fetch_public_page_details_extracts_content_and_metadata(monkeypatch):
    monkeypatch.setattr(main, "is_public_web_url", lambda url: True)
    html = (
        "<html><head><title>Материал</title>"
        '<meta property="og:description" content="Описание материала">'
        "<script>не показывать</script></head>"
        "<body><nav>меню</nav><main><h1>Главная мысль</h1>"
        "<p>Важный факт со страницы.</p></main></body></html>"
    )

    async def handler(request):
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=html)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await main.fetch_public_page_details(client, "https://example.com/article")
    result = asyncio.run(run())

    assert result["ok"] is True
    assert result["title"] == "Материал"
    assert result["description"] == "Описание материала"
    assert "Главная мысль" in result["text"]
    assert "Важный факт со страницы." in result["text"]
    assert "не показывать" not in result["text"]
    assert "меню" not in result["text"]


def test_fetch_public_page_details_reports_http_errors(monkeypatch):
    monkeypatch.setattr(main, "is_public_web_url", lambda url: True)

    async def handler(request):
        return httpx.Response(403, request=request)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await main.fetch_public_page_details(client, "https://example.com/private")
    result = asyncio.run(run())

    assert result["ok"] is False
    assert "HTTP 403" in result["error"]
    assert result["text"] == ""


def test_fetch_public_page_details_rejects_non_html(monkeypatch):
    monkeypatch.setattr(main, "is_public_web_url", lambda url: True)

    async def handler(request):
        return httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await main.fetch_public_page_details(client, "https://example.com/file.pdf")
    result = asyncio.run(run())

    assert result["ok"] is False
    assert "не HTML" in result["error"]


def test_public_page_reader_blocks_local_and_non_http_urls():
    assert main.is_public_web_url("file:///etc/passwd") is False
    assert main.is_public_web_url("http://127.0.0.1/admin") is False
    assert main.is_public_web_url("http://localhost/") is False
    assert main.is_public_web_url("https://user:pass@example.com/") is False
