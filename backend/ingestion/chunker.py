import re

from backend.ingestion.models import IngestedChunk, SourceMetadata


def chunk_text(metadata: SourceMetadata, text: str, max_chars: int = 700) -> list[IngestedChunk]:
    """Split by paragraphs first, then lines, preserving stable character offsets."""

    normalized = re.sub(r"\r\n?", "\n", text).strip()
    if not normalized:
        raise ValueError(f"{metadata.source_id} produced no ingestible text")

    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", normalized) if part.strip()]
    chunks: list[IngestedChunk] = []
    cursor = 0
    buffer = ""
    buffer_start = 0

    def flush() -> None:
        nonlocal buffer, buffer_start
        if not buffer.strip():
            buffer = ""
            return
        ordinal = len(chunks) + 1
        chunk_text_value = buffer.strip()
        start = normalized.find(chunk_text_value, buffer_start)
        if start < 0:
            start = buffer_start
        end = start + len(chunk_text_value)
        chunks.append(
            IngestedChunk(
                chunk_id=f"{metadata.source_id}:{ordinal:03d}",
                source_id=metadata.source_id,
                citation_id=f"{metadata.source_id}#chunk-{ordinal:03d}",
                text=chunk_text_value,
                ordinal=ordinal,
                char_start=start,
                char_end=end,
                department=metadata.department,
                sensitivity=metadata.sensitivity,
                allowed_roles=metadata.allowed_roles,
                source_type=metadata.source_type,
                raw_path=metadata.path,
                title=metadata.title,
            )
        )
        buffer = ""
        buffer_start = end

    for paragraph in paragraphs:
        paragraph_start = normalized.find(paragraph, cursor)
        if paragraph_start >= 0:
            cursor = paragraph_start + len(paragraph)
        if len(paragraph) > max_chars:
            flush()
            for line in _split_long_text(paragraph, max_chars):
                buffer = line
                buffer_start = paragraph_start
                flush()
            continue
        candidate = f"{buffer}\n\n{paragraph}".strip() if buffer else paragraph
        if len(candidate) > max_chars:
            flush()
            buffer = paragraph
            buffer_start = paragraph_start if paragraph_start >= 0 else cursor
        else:
            if not buffer:
                buffer_start = paragraph_start if paragraph_start >= 0 else cursor
            buffer = candidate

    flush()
    return chunks


def _split_long_text(value: str, max_chars: int) -> list[str]:
    words = value.split()
    parts: list[str] = []
    current: list[str] = []
    current_len = 0
    for word in words:
        added = len(word) + (1 if current else 0)
        if current and current_len + added > max_chars:
            parts.append(" ".join(current))
            current = [word]
            current_len = len(word)
        else:
            current.append(word)
            current_len += added
    if current:
        parts.append(" ".join(current))
    return parts
