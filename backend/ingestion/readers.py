from pathlib import Path
import csv
import json

from pypdf import PdfReader


def read_document_text(path: Path, source_type: str) -> str:
    if source_type == "pdf":
        return _read_pdf(path)
    if source_type == "csv":
        return _read_csv(path)
    if source_type == "json":
        return _read_json(path)
    if source_type in {"markdown", "text"}:
        return path.read_text(encoding="utf-8")
    raise ValueError(f"unsupported source_type: {source_type}")


def _read_pdf(path: Path) -> str:
    reader = PdfReader(str(path))
    page_text = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(text.strip() for text in page_text if text.strip())


def _read_csv(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return ""
    lines = []
    for index, row in enumerate(rows, start=1):
        fields = "; ".join(f"{key}={value}" for key, value in row.items())
        lines.append(f"row {index}: {fields}")
    return "\n".join(lines)


def _read_json(path: Path) -> str:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return "\n".join(json.dumps(item, sort_keys=True) for item in payload)
    return json.dumps(payload, indent=2, sort_keys=True)
