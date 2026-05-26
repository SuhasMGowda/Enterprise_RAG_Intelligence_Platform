from collections.abc import AsyncIterator
from dataclasses import dataclass
import logging

from openai import AsyncOpenAI

from backend.config import Settings
from backend.llm.grounded import (
    INSUFFICIENT,
    build_citations,
    build_grounded_prompt,
    calculate_confidence,
    generate_grounded_answer,
    validate_answer,
)
from backend.models.schemas import Citation, EvidenceTraceItem

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GroundedAnswer:
    answer: str
    citations: list[Citation]
    confidence: float
    provider: str
    prompt: str


class LocalGroundedProvider:
    name = "local"

    async def generate(
        self,
        *,
        question: str,
        route: str,
        evidence: list[EvidenceTraceItem],
        texts: dict[str, str],
    ) -> GroundedAnswer:
        answer, citations, confidence, prompt = generate_grounded_answer(question, route, evidence, texts)
        return GroundedAnswer(answer, citations, confidence, self.name, prompt)


class OpenAIGroundedProvider:
    name = "openai"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)

    async def generate(
        self,
        *,
        question: str,
        route: str,
        evidence: list[EvidenceTraceItem],
        texts: dict[str, str],
    ) -> GroundedAnswer:
        prompt = build_grounded_prompt(question, evidence, texts) + (
            "\n\nReturn a concise answer. Every factual sentence must include one of the citation IDs exactly "
            "as shown, in square brackets. Do not cite sources that are not provided."
        )
        citations = build_citations(evidence, texts)
        if not citations:
            return GroundedAnswer(INSUFFICIENT, [], 0.0, self.name, prompt)

        response = await self.client.responses.create(
            model=self.settings.openai_model,
            input=prompt,
            temperature=0,
        )
        answer = _extract_response_text(response)
        if not validate_answer(answer, citations):
            logger.warning("OpenAI answer failed grounding validation")
            return GroundedAnswer(INSUFFICIENT, [], 0.0, self.name, prompt)
        return GroundedAnswer(
            answer=answer,
            citations=citations,
            confidence=calculate_confidence(evidence, citations),
            provider=self.name,
            prompt=prompt,
        )


async def generate_with_fallback(
    *,
    settings: Settings,
    question: str,
    route: str,
    evidence: list[EvidenceTraceItem],
    texts: dict[str, str],
) -> GroundedAnswer:
    local = LocalGroundedProvider()
    if not settings.openai_api_key:
        return await local.generate(question=question, route=route, evidence=evidence, texts=texts)

    try:
        return await OpenAIGroundedProvider(settings).generate(
            question=question,
            route=route,
            evidence=evidence,
            texts=texts,
        )
    except Exception as exc:
        logger.warning("OpenAI generation failed; falling back to local provider", extra={"error": str(exc)})
        local_answer = await local.generate(question=question, route=route, evidence=evidence, texts=texts)
        return GroundedAnswer(
            answer=local_answer.answer,
            citations=local_answer.citations,
            confidence=local_answer.confidence,
            provider="local_fallback",
            prompt=local_answer.prompt,
        )


async def stream_answer_tokens(answer: str) -> AsyncIterator[str]:
    for token in answer.split():
        yield token + " "


def _extract_response_text(response) -> str:
    output_text = getattr(response, "output_text", None)
    if output_text:
        return str(output_text).strip()
    parts: list[str] = []
    for item in getattr(response, "output", []) or []:
        for content in getattr(item, "content", []) or []:
            text = getattr(content, "text", None)
            if text:
                parts.append(str(text))
    return " ".join(parts).strip()
