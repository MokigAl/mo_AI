import base64
import io
import sys
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "documents.sqlite3")
    monkeypatch.setattr(main, "COOKIE_SECURE", False)
    monkeypatch.setattr(main, "MODEL_API_KEY", "")
    monkeypatch.setattr(main, "verify_turnstile", lambda token, expected_action="register": None)
    main.init_db()
    with TestClient(main.app) as test_client:
        yield test_client


def same_origin():
    return {"Origin": "http://testserver"}


def register(client, username):
    return client.post("/api/register", headers=same_origin(), json={
        "username": username, "password": "strong-password-123", "turnstile_token": "test-token"
    })


def make_docx(paragraphs):
    stream = io.BytesIO()
    xml_parts = []
    for text, style in paragraphs:
        style_xml = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        xml_parts.append(f"<w:p>{style_xml}<w:r><w:t>{text}</w:t></w:r></w:p>")
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>' + "".join(xml_parts) + '</w:body></w:document>'
    )
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", xml)
    return stream.getvalue()


def upload_doc(client, name="contract.docx", content=None):
    raw = content or make_docx([
        ("Условия оплаты и сроки поставки", "Heading1"),
        ("Оплата производится в течение десяти рабочих дней после получения счёта.", ""),
        ("Поставка товара осуществляется в течение тридцати календарных дней.", ""),
    ])
    return client.post("/api/documents", headers=same_origin(), json={
        "name": name, "data": base64.b64encode(raw).decode("ascii")
    })


def test_docx_extraction_preserves_sections_and_chunks_have_locations():
    segments = main.extract_document_segments("contract.docx", make_docx([
        ("Условия оплаты", "Heading1"),
        ("Оплата производится в течение десяти рабочих дней.", ""),
        ("Сроки поставки", "Heading1"),
        ("Поставка за тридцать дней.", ""),
    ]))
    assert segments[0]["location"] == "Раздел: Условия оплаты"
    assert "десяти рабочих дней" in segments[0]["text"]
    chunks = main.chunk_document_segments(segments)
    assert chunks and all(item["location"].startswith("Раздел:") for item in chunks)


def test_document_upload_indexes_and_searches_private_content(client, monkeypatch):
    register(client, "doc_owner")
    monkeypatch.setattr(main, "expand_document_search_query", lambda query: _no_expansion(query))
    uploaded = upload_doc(client)
    assert uploaded.status_code == 200
    doc_id = uploaded.json()["id"]
    assert uploaded.json()["chunk_count"] >= 1
    listing = client.get("/api/documents").json()["items"]
    assert len(listing) == 1 and listing[0]["id"] == doc_id
    found = client.post("/api/documents/search", headers=same_origin(), json={
        "query": "сроки поставки", "document_ids": [doc_id], "semantic": True
    })
    assert found.status_code == 200
    assert found.json()["items"]
    assert found.json()["items"][0]["filename"] == "contract.docx"
    assert found.json()["items"][0]["location"] == "Раздел: Условия оплаты и сроки поставки"


async def _no_expansion(query):
    return [], False


def test_document_access_isolated_between_accounts(client, monkeypatch):
    register(client, "doc_first")
    uploaded = upload_doc(client)
    doc_id = uploaded.json()["id"]
    second = TestClient(main.app)
    try:
        register(second, "doc_second")
        assert second.get("/api/documents").json()["items"] == []
        assert second.get(f"/api/documents/{doc_id}/download").status_code == 404
        assert second.delete(f"/api/documents/{doc_id}", headers=same_origin()).status_code == 404
        search = second.post("/api/documents/search", headers=same_origin(), json={
            "query": "условия оплаты", "document_ids": [doc_id], "semantic": False
        })
        assert search.status_code == 404
    finally:
        second.close()


def test_document_upload_rejects_mismatched_and_unsupported_files(client):
    register(client, "doc_validation")
    invalid = client.post("/api/documents", headers=same_origin(), json={
        "name": "fake.pdf", "data": base64.b64encode(b"not a pdf").decode("ascii")
    })
    assert invalid.status_code == 422
    unsupported = client.post("/api/documents", headers=same_origin(), json={
        "name": "notes.txt", "data": base64.b64encode(b"hello world").decode("ascii")
    })
    assert unsupported.status_code == 415


def test_document_delete_removes_index_and_original_file(client, monkeypatch):
    register(client, "doc_delete")
    monkeypatch.setattr(main, "expand_document_search_query", lambda query: _no_expansion(query))
    doc_id = upload_doc(client).json()["id"]
    assert client.get(f"/api/documents/{doc_id}/download").status_code == 200
    assert client.delete(f"/api/documents/{doc_id}", headers=same_origin()).status_code == 200
    assert client.get(f"/api/documents/{doc_id}/download").status_code == 404
    result = client.post("/api/documents/search", headers=same_origin(), json={
        "query": "десяти рабочих дней", "semantic": False
    })
    assert result.json()["items"] == []


def test_anna_can_ask_followups_about_selected_library_documents(client, monkeypatch):
    register(client, "doc_qa")
    doc_id = upload_doc(client).json()["id"]
    monkeypatch.setattr(main, "anna_provider_config", lambda: ("https://provider.test/v1", "key", "test-model"))
    monkeypatch.setattr(main, "expand_document_search_query", lambda query: _no_expansion(query))
    observed = []

    async def fake_stream(messages, model, agent):
        observed.append(messages[-1]["content"])
        yield "По документу срок оплаты составляет десять рабочих дней."

    monkeypatch.setattr(main, "stream_model_completion", fake_stream)
    first = client.post("/api/chat/stream", headers=same_origin(), json={
        "message": "Какой срок оплаты?", "agent": "anna", "document_ids": [doc_id]
    })
    assert first.status_code == 200
    assert "event: done" in first.text
    chat_id = client.get("/api/chats").json()[0]["id"]
    history = client.get(f"/api/chats/{chat_id}").json()
    assert history["document_ids"] == [doc_id]
    assert "Источник: contract.docx" in observed[0]

    second = client.post("/api/chat/stream", headers=same_origin(), json={
        "message": "А сколько длится поставка?", "agent": "anna", "chat_id": chat_id
    })
    assert second.status_code == 200
    assert "Источник: contract.docx" in observed[1]
    assert "тридцати календарных дней" in observed[1]


def test_mark_cannot_query_library_documents(client):
    register(client, "mark_doc")
    response = client.post("/api/chat", headers=same_origin(), json={
        "message": "Прочитай файл", "agent": "mark", "document_ids": [1]
    })
    assert response.status_code == 403
