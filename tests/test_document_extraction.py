import io
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main


def make_docx(text: str) -> bytes:
    stream = io.BytesIO()
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body><w:p><w:r><w:t>' + text + '</w:t></w:r></w:p></w:body></w:document>'
    )
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", xml)
    return stream.getvalue()


def test_docx_text_is_extracted_as_plain_text():
    result = main.extract_document_text("notes.docx", make_docx("Основной текст документа"))
    assert result == "Основной текст документа"


def test_docx_without_document_xml_is_rejected():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("other.xml", "<root />")
    with pytest.raises(ValueError, match="основной текст"):
        main.extract_document_text("empty.docx", stream.getvalue())


def test_pdf_signature_and_file_size_are_validated():
    with pytest.raises(ValueError, match="корректный PDF"):
        main.extract_document_text("broken.pdf", b"not a pdf")
    with pytest.raises(ValueError, match="8 МБ"):
        main.extract_document_text("large.pdf", b"x" * (8 * 1024 * 1024 + 1))


def test_chat_accepts_up_to_six_images_and_two_documents():
    payload = main.ChatInput(
        message="Проанализируй",
        images=["data:image/jpeg;base64,AA=="] * 6,
        documents=[{"name": "a.pdf", "data": "AA=="}, {"name": "b.docx", "data": "AA=="}],
    )
    assert len(payload.images) == 6
    assert len(payload.documents) == 2


def test_chat_rejects_more_than_six_images_or_two_documents():
    with pytest.raises(Exception):
        main.ChatInput(message="x", images=["x"] * 7)
    with pytest.raises(Exception):
        main.ChatInput(message="x", documents=[{"name": "a"}, {"name": "b"}, {"name": "c"}])
