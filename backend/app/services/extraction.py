"""Text/table extraction with an OCR adapter. Failures raise ExtractionError; they are never swallowed."""

import csv
import re
from dataclasses import dataclass
from pathlib import Path

ROWS_PER_SEGMENT = 40
MAX_CHUNK = 900


class ExtractionError(Exception):
    pass


@dataclass
class Segment:
    text: str
    page: int | None = None
    section: str | None = None


def ocr_image(path: Path) -> str:
    """OCR adapter. Uses pytesseract when installed; otherwise fails loudly so the UI shows 'failed'."""
    try:
        import pytesseract
        from PIL import Image

        text = pytesseract.image_to_string(Image.open(path))
    except ImportError as exc:
        raise ExtractionError("OCR engine is not installed (see README: optional OCR setup)") from exc
    except Exception as exc:  # tesseract binary missing, corrupt image, ...
        raise ExtractionError(f"OCR failed: {type(exc).__name__}") from exc
    if not text.strip():
        raise ExtractionError("OCR found no text in the image")
    return text


def _pdf(path: Path) -> list[Segment]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(str(path))
        pages = [(i + 1, (p.extract_text() or "").strip()) for i, p in enumerate(reader.pages)]
    except Exception as exc:
        raise ExtractionError(f"PDF could not be read: {type(exc).__name__}") from exc
    segs = [Segment(t, page=n) for n, t in pages if t]
    if not segs:
        raise ExtractionError("No extractable text in PDF (scanned PDF? OCR is not configured for PDFs)")
    return segs


def _docx(path: Path) -> list[Segment]:
    import docx

    try:
        d = docx.Document(str(path))
    except Exception as exc:
        raise ExtractionError(f"DOCX could not be read: {type(exc).__name__}") from exc
    segs: list[Segment] = []
    section: str | None = None
    for p in d.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        if p.style is not None and p.style.name.lower().startswith("heading"):
            section = t[:200]
        segs.append(Segment(t, page=1, section=section))
    for ti, table in enumerate(d.tables, 1):
        rows = [" | ".join(c.text.strip() for c in r.cells) for r in table.rows]
        if rows:
            segs.append(Segment("\n".join(rows), page=1, section=f"Table {ti}"))
    if not segs:
        raise ExtractionError("DOCX contains no text")
    return segs


def _rows_to_segments(header: list[str], rows: list[list[str]], section: str) -> list[Segment]:
    segs = []
    for i in range(0, len(rows), ROWS_PER_SEGMENT):
        batch = rows[i : i + ROWS_PER_SEGMENT]
        lines = [" | ".join(header)] + [" | ".join(r) for r in batch]
        segs.append(Segment("\n".join(lines), page=i // ROWS_PER_SEGMENT + 1, section=section))
    return segs


def _xlsx(path: Path) -> list[Segment]:
    from openpyxl import load_workbook

    try:
        wb = load_workbook(str(path), read_only=True, data_only=True)
    except Exception as exc:
        raise ExtractionError(f"XLSX could not be read: {type(exc).__name__}") from exc
    segs: list[Segment] = []
    for ws in wb.worksheets:
        grid = [["" if c is None else str(c) for c in row] for row in ws.iter_rows(values_only=True)]
        grid = [r for r in grid if any(x.strip() for x in r)]
        if grid:
            segs += _rows_to_segments(grid[0], grid[1:], f"Sheet: {ws.title}")
    if not segs:
        raise ExtractionError("Workbook contains no data")
    return segs


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip() for h in (reader.fieldnames or [])]
            rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in reader]
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ExtractionError("CSV could not be parsed (expected UTF-8 text)") from exc
    if not header or not rows:
        raise ExtractionError("CSV has no header or no rows")
    return header, rows


def _csv(path: Path) -> list[Segment]:
    header, rows = read_csv_rows(path)
    return _rows_to_segments(header, [[r.get(h, "") for h in header] for r in rows], "CSV")


def _txt(path: Path) -> list[Segment]:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ExtractionError("Text file must be UTF-8") from exc
    if not text.strip():
        raise ExtractionError("File is empty")
    return [Segment(text.strip(), page=1)]


def extract(path: Path, ext: str) -> list[Segment]:
    ext = ext.lower().lstrip(".")
    if ext == "pdf":
        return _pdf(path)
    if ext == "docx":
        return _docx(path)
    if ext == "xlsx":
        return _xlsx(path)
    if ext == "csv":
        return _csv(path)
    if ext == "txt":
        return _txt(path)
    if ext in {"png", "jpg", "jpeg", "webp", "gif", "bmp"}:
        return [Segment(ocr_image(path), page=1, section="OCR")]
    raise ExtractionError(f"Unsupported file type: {ext}")


def chunk_segments(segments: list[Segment]) -> list[Segment]:
    """Split on paragraph boundaries into <=MAX_CHUNK windows, keeping page/section metadata."""
    out: list[Segment] = []
    for seg in segments:
        buf = ""
        for para in re.split(r"\n+", seg.text):
            para = para.strip()
            if not para:
                continue
            while len(para) > MAX_CHUNK:  # very long line: hard split at a space
                cut = para.rfind(" ", 0, MAX_CHUNK) or MAX_CHUNK
                if buf:
                    out.append(Segment(buf, seg.page, seg.section))
                    buf = ""
                out.append(Segment(para[:cut], seg.page, seg.section))
                para = para[cut:].strip()
            if len(buf) + len(para) + 1 > MAX_CHUNK and buf:
                out.append(Segment(buf, seg.page, seg.section))
                buf = ""
            buf = f"{buf}\n{para}".strip()
        if buf:
            out.append(Segment(buf, seg.page, seg.section))
    return out
