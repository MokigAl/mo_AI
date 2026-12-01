import io
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from pypdf import PdfReader

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_EXTRACTED_CHARS = 500_000
MAX_PDF_PAGES = 150
CHUNK_CHARS = 1400
CHUNK_OVERLAP = 180


def safe_document_name(filename: str) -> str:
    name = Path(str(filename or "document")).name.replace("\x00", "").strip()
    name = re.sub(r"[\r\n\t]", " ", name)
    name = re.sub(r"[^A-Za-zА-Яа-яЁё0-9 ._()\-]", "_", name)
    return (name[:160] or "document")


def extract_document_segments(filename: str, content: bytes) -> list[dict[str, str]]:
    """Extract bounded, location-aware text from PDF/DOCX; never execute document content."""
    suffix = Path(filename or "").suffix.lower()
    if not content or len(content) > MAX_FILE_BYTES:
        raise ValueError("Документ пустой или превышает 20 МБ.")
    segments: list[dict[str, str]] = []
    total = 0
    if suffix == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise ValueError("Файл не похож на корректный PDF.")
        try:
            reader = PdfReader(io.BytesIO(content), strict=False)
            if reader.is_encrypted:
                raise ValueError("PDF защищён паролем. Загрузи незашифрованную копию.")
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ValueError(f"PDF содержит больше {MAX_PDF_PAGES} страниц.")
            for page_no, page in enumerate(reader.pages, start=1):
                value = re.sub(r"\s+", " ", (page.extract_text() or "")).strip()
                if not value:
                    continue
                remaining = MAX_EXTRACTED_CHARS - total
                if remaining <= 0:
                    break
                value = value[:remaining]
                segments.append({"location": f"Страница {page_no}", "text": value})
                total += len(value)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("Не удалось прочитать PDF. Проверь, что файл не повреждён.") from exc
    elif suffix == ".docx":
        if not zipfile.is_zipfile(io.BytesIO(content)):
            raise ValueError("Файл DOCX повреждён.")
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                names = archive.namelist()
                if "word/document.xml" not in names:
                    raise ValueError("В DOCX не найден основной текст документа.")
                if len(names) > 250 or sum(item.file_size for item in archive.infolist()) > 25 * 1024 * 1024:
                    raise ValueError("Структура DOCX превышает безопасный лимит.")
                if any(name.lower().endswith("vbaproject.bin") for name in names):
                    raise ValueError("DOCX с внедрёнными макросами не поддерживается.")
                xml = archive.read("word/document.xml")
                if len(xml) > 8 * 1024 * 1024 or b"<!DOCTYPE" in xml.upper() or b"<!ENTITY" in xml.upper():
                    raise ValueError("DOCX содержит недопустимые XML-конструкции.")
            root = ET.fromstring(xml)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            current_heading = "Документ"
            for paragraph in root.findall(".//w:body//w:p", ns):
                text = "".join(node.text or "" for node in paragraph.findall(".//w:t", ns)).strip()
                if not text:
                    continue
                style_node = paragraph.find("./w:pPr/w:pStyle", ns)
                style = style_node.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val", "") if style_node is not None else ""
                if style.lower().startswith("heading") or style.lower().startswith("title"):
                    current_heading = text[:160]
                    location = "Раздел: " + current_heading
                else:
                    location = "Раздел: " + current_heading
                remaining = MAX_EXTRACTED_CHARS - total
                if remaining <= 0:
                    break
                text = text[:remaining]
                if segments and segments[-1]["location"] == location:
                    segments[-1]["text"] += "\n" + text
                else:
                    segments.append({"location": location, "text": text})
                total += len(text)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("Не удалось безопасно прочитать DOCX. Проверь структуру файла.") from exc
    else:
        raise ValueError("Поддерживаются только PDF и DOCX.")
    segments = [item for item in segments if item["text"].strip()]
    if not segments:
        raise ValueError("Не удалось извлечь текст. Возможно, PDF — скан без текстового слоя.")
    return segments


def chunk_document_segments(segments: list[dict[str, str]]) -> list[dict[str, str | int]]:
    chunks: list[dict[str, str | int]] = []
    for segment in segments:
        text = re.sub(r"\s+", " ", str(segment.get("text", ""))).strip()
        location = str(segment.get("location", "Документ"))[:180]
        start = 0
        while start < len(text) and len(chunks) < 400:
            end = min(len(text), start + CHUNK_CHARS)
            if end < len(text):
                boundary = text.rfind(" ", start + CHUNK_CHARS // 2, end)
                if boundary > start:
                    end = boundary
            value = text[start:end].strip()
            if value:
                chunks.append({"chunk_index": len(chunks), "location": location, "content": value})
            if end >= len(text):
                break
            start = max(start + 1, end - CHUNK_OVERLAP)
    return chunks
