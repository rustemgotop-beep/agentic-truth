"""Локальное извлечение текста с привязкой фрагмента к физической странице."""
import hashlib
from io import BytesIO
from pathlib import Path
import re
from pypdf import PdfReader
from pypdf.errors import PyPdfError


def fragments(text, limit=900):
    text = re.sub(r"[ \t]+", " ", text.replace("\u00ad", "")).strip()
    while len(text) > limit:
        cut = max(text.rfind(mark, limit//2, limit) for mark in ("\n", ". "))
        if cut < 0:
            cut = text.rfind(" ", limit//2, limit)
        cut = cut + 1 if cut >= 0 else limit
        yield text[:cut].strip()
        text = text[cut:].lstrip()
    if text:
        yield text


def extract_pdf(data, name, first=1, last=None):
    if len(data) > 20 * 1024**2 or b"%PDF-" not in data[:1024]:
        raise ValueError("Ожидается PDF размером до 20 МБ.")
    title = Path(name).stem.strip()[:120] or "Учебный материал"
    digest = hashlib.sha256(data).hexdigest()
    items, empty = [], []
    try:
        reader = PdfReader(BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise ValueError("Файл зашифрован. Выберите открытый PDF.")
        pages = len(reader.pages)
        end = min(last or pages, pages)
        if first < 1 or first > end or end-first >= 50:
            raise ValueError("Выберите от 1 до 50 существующих страниц.")
        for number in range(first, end+1):
            text = reader.pages[number-1].extract_text() or ""
            if not text.strip():
                empty.append(number)
            for part, chunk in enumerate(fragments(text), 1):
                if len(items) >= 300:
                    raise ValueError("Слишком много текста. Выберите меньший диапазон.")
                items.append(dict(id=f"pdf_{digest}_{number}_{part}", category="PDF",
                                  theorem=chunk.splitlines()[0][:100], source=f"{title} · с. {number}",
                                  content=chunk, page=number, part=part, document_sha256=digest, tags=[]))
    except (PyPdfError, OSError, IndexError, KeyError, TypeError, RecursionError) as exc:
        raise ValueError("Не удалось прочитать структуру PDF.") from exc
    return dict(items=items, empty_pages=empty, page_count=pages)
