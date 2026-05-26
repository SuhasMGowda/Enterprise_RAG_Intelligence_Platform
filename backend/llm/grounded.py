from __future__ import annotations

import logging
import re

from backend.models.schemas import Citation, EvidenceTraceItem

logger = logging.getLogger(__name__)
INSUFFICIENT = "Insufficient authorized information available."


def build_grounded_prompt(question: str, evidence: list[EvidenceTraceItem], texts: dict[str, str]) -> str:
    blocks = []
    for item in evidence:
        text = texts.get(item.chunk_id, "")
        blocks.append(f"[{item.citation_id}] {text}")
    return (
        "Answer using only the authorized evidence below. "
        "If the evidence is insufficient, say exactly: "
        f"{INSUFFICIENT}\n\nQuestion: {question}\n\nEvidence:\n" + "\n\n".join(blocks)
    )


def generate_grounded_answer(
    question: str,
    route: str,
    evidence: list[EvidenceTraceItem],
    texts: dict[str, str],
) -> tuple[str, list[Citation], float, str]:
    if not evidence or evidence[0].final_evidence_score < 0.08:
        return INSUFFICIENT, [], 0.0, build_grounded_prompt(question, evidence, texts)

    citations = [_citation_for(item, texts.get(item.chunk_id, "")) for item in evidence if texts.get(item.chunk_id)]
    answer = _compose_answer(question, route, evidence, texts)
    if not validate_answer(answer, citations):
        logger.info("answer validation failed, falling back to insufficient information")
        return INSUFFICIENT, [], 0.0, build_grounded_prompt(question, evidence, texts)

    confidence = calculate_confidence(evidence, citations)
    return answer, citations, confidence, build_grounded_prompt(question, evidence, texts)


def build_citations(evidence: list[EvidenceTraceItem], texts: dict[str, str]) -> list[Citation]:
    return [_citation_for(item, texts.get(item.chunk_id, "")) for item in evidence if texts.get(item.chunk_id)]


def validate_answer(answer: str, citations: list[Citation]) -> bool:
    if answer == INSUFFICIENT:
        return True
    return bool(citations) and bool(re.search(r"\[[a-z0-9_\-]+#chunk-\d{3}\]", answer))


def calculate_confidence(evidence: list[EvidenceTraceItem], citations: list[Citation]) -> float:
    if not evidence or not citations:
        return 0.0
    top_score = evidence[0].final_evidence_score
    source_diversity = len({item.source_id for item in evidence}) / max(len(evidence), 1)
    citation_coverage = min(len(citations) / max(len(evidence), 1), 1.0)
    return round(min(0.98, (0.62 * top_score) + (0.2 * source_diversity) + (0.18 * citation_coverage)), 2)


def _compose_answer(
    question: str,
    route: str,
    evidence: list[EvidenceTraceItem],
    texts: dict[str, str],
) -> str:
    if route == "finance":
        prefix = "Authorized finance evidence shows"
    elif route == "security_logs":
        prefix = "Authorized security evidence indicates"
    elif route == "multi_source":
        prefix = "Across the authorized sources"
    elif route == "policy":
        prefix = "The authorized policy evidence states"
    else:
        prefix = "The authorized evidence states"

    sentence_parts: list[str] = []
    question_terms = set(_tokens(question))
    for item in evidence[:3]:
        text = texts.get(item.chunk_id, "")
        sentence = _best_sentence(text, question_terms) or _first_sentence(text)
        if sentence:
            sentence_parts.append(f"{sentence} [{item.citation_id}]")
    if not sentence_parts:
        return INSUFFICIENT
    return f"{prefix}: " + " ".join(sentence_parts)


def _citation_for(item: EvidenceTraceItem, text: str) -> Citation:
    return Citation(
        citation_id=item.citation_id,
        source_id=item.source_id,
        title=item.title,
        source_type=item.source_type,
        snippet=_snippet(text),
    )


def _best_sentence(text: str, question_terms: set[str]) -> str:
    candidates = re.split(r"(?<=[.!?])\s+", text.replace("\n", " "))
    ranked = sorted(
        ((len(question_terms & set(_tokens(sentence))), sentence.strip()) for sentence in candidates if sentence.strip()),
        reverse=True,
    )
    return ranked[0][1] if ranked and ranked[0][0] > 0 else ""


def _first_sentence(text: str) -> str:
    return (re.split(r"(?<=[.!?])\s+", text.replace("\n", " ").strip())[0] or "").strip()


def _snippet(text: str, limit: int = 220) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rstrip() + "..."


def _tokens(value: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", value.lower())
