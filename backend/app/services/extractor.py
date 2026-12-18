"""Dual-provider LLM extraction and crop hydration for answer-sheet pages."""

import asyncio
import base64
import logging
import math
import re
from io import BytesIO

import httpx
from PIL import Image
from pydantic import ValidationError

from ..config import settings
from ..models import ExtractionBlock
from ..schemas import LeanPageExtraction
from .storage import MinioStorageService


logger = logging.getLogger(__name__)

EXTRACTION_PROMPT = (
    "Digitize ALL foreground handwritten content on this answer sheet in reading order. "
    "Ignore faint bleed-through ink from the back of the page. "
    "Group contiguous prose lines into single paragraph blocks.\n"
    "Block types (t):\n"
    '- "t": prose paragraphs, headings, numbered labels, and inline math ($...$).\n'
    '- "e": ONLY standalone, centered/indented display equations on their own line(s), wrapped in $$...$$. NEVER create an "e" block for math already inside a "t" paragraph.\n'
    '- "d": node-and-arrow flowcharts, trees, or state diagrams convertible to valid Mermaid syntax (e.g., graph TD). NEVER use "d" for physical drawings.\n'
    '- "s": ANY freehand drawing, geometry figure, circuit, graph plot, or physics/biology sketch (including internal labels). Set m="" for "s".\n'
    "Rules:\n"
    "- Keep external paragraphs as separate \"t\" or \"e\" blocks without cutting into adjacent \"s\" drawings.\n"
    "- Use standard JSON newlines for line breaks, and double-escape ONLY LaTeX backslashes (e.g., \\\\frac, \\\\theta, \\\\right).\n"
    "- Return complete enclosing [ymin, xmin, ymax, xmax] integer coordinates (0-1000) with slight margin so tall symbols and arrows are never clipped."
)

_BLOCK_TYPES = {"t": "txt", "e": "eq", "d": "diag", "s": "sketch"}


def _prepare_jpeg_base64(png_bytes: bytes) -> str:
    """Convert a page PNG to a compact JPEG without changing its aspect ratio."""

    with Image.open(BytesIO(png_bytes)) as source:
        image = source.convert("RGB")
    try:
        width, height = image.size
        longest_side = max(width, height)
        if longest_side > 1600:
            scale = 1600 / longest_side
            resized = image.resize(
                (max(1, round(width * scale)), max(1, round(height * scale))),
                Image.Resampling.LANCZOS,
            )
            image.close()
            image = resized

        with BytesIO() as output:
            image.save(output, format="JPEG", quality=85, optimize=True)
            return base64.b64encode(output.getvalue()).decode("ascii")
    finally:
        image.close()


def _response_json_text(text: str) -> str:
    """Remove an optional Markdown JSON fence from a provider response."""

    match = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", text, re.DOTALL | re.I)
    return match.group(1) if match else text


async def _call_gemini(jpeg_b64: str) -> LeanPageExtraction:
    """Call Gemini/Gemma using its native generateContent JSON-schema mode."""

    api_key = settings.GEMINI_API_KEY.get_secret_value()
    url = (
        f"{settings.GEMINI_API_BASE.rstrip('/')}/models/"
        f"{settings.GEMINI_MODEL}:generateContent"
    )
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": EXTRACTION_PROMPT},
                    {
                        "inline_data": {
                            "mime_type": "image/jpeg",
                            "data": jpeg_b64,
                        }
                    },
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
            "responseJsonSchema": LeanPageExtraction.model_json_schema(),
        },
    }
    async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
        response = await client.post(url, params={"key": api_key}, json=payload)
        response.raise_for_status()
    response_text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
    return LeanPageExtraction.model_validate_json(_response_json_text(response_text))


async def _call_groq(jpeg_b64: str) -> LeanPageExtraction:
    """Call Groq's OpenAI-compatible chat-completions endpoint."""

    api_key = settings.GROQ_API_KEY.get_secret_value()
    url = f"{settings.GROQ_API_BASE.rstrip('/')}/chat/completions"
    payload = {
        "model": settings.GROQ_MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": EXTRACTION_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{jpeg_b64}"
                        },
                    },
                ],
            }
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "page_extraction",
                "strict": False,
                "schema": LeanPageExtraction.model_json_schema(),
            },
        },
        "temperature": 0.1,
    }
    async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
        response = await client.post(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        )
        response.raise_for_status()
    response_text = response.json()["choices"][0]["message"]["content"]
    return LeanPageExtraction.model_validate_json(response_text)


def _provider_order(provider_override: str | None) -> list[str]:
    configured = {
        "gemini": bool(settings.GEMINI_API_KEY.get_secret_value()),
        "groq": bool(settings.GROQ_API_KEY.get_secret_value()),
    }
    preferred = provider_override or settings.LLM_PRIMARY_PROVIDER
    order = [preferred, "groq" if preferred == "gemini" else "gemini"]
    return [provider for provider in order if configured[provider]]


async def _extract_from_provider_order(
    jpeg_b64: str,
    provider_override: str | None,
) -> LeanPageExtraction:
    provider_methods = {"gemini": _call_gemini, "groq": _call_groq}
    providers = _provider_order(provider_override)
    if not providers:
        raise RuntimeError("No LLM provider API key is configured.")

    last_error: Exception | None = None
    for index, provider in enumerate(providers):
        try:
            return await provider_methods[provider](jpeg_b64)
        except (
            httpx.HTTPError,
            ValidationError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
        ) as error:
            last_error = error
            if index < len(providers) - 1:
                status_code = (
                    error.response.status_code
                    if isinstance(error, httpx.HTTPStatusError)
                    else None
                )
                logger.warning(
                    "%s extraction failed (%s, status=%s); trying fallback provider",
                    provider,
                    type(error).__name__,
                    status_code,
                )
    if last_error is None:
        raise RuntimeError("No LLM provider was attempted.")
    raise RuntimeError("All configured LLM providers failed.") from last_error


def _clamp_bbox(bbox: list[int]) -> list[int]:
    """Clamp and normalize a [ymin, xmin, ymax, xmax] bounding box."""

    if len(bbox) != 4:
        raise ValueError("An extraction block must have four bounding-box values.")
    ymin, xmin, ymax, xmax = (max(0, min(1000, int(value))) for value in bbox)
    if ymax <= ymin:
        if ymin == 1000:
            ymin = 999
        ymax = ymin + 1
    if xmax <= xmin:
        if xmin == 1000:
            xmin = 999
        xmax = xmin + 1
    return [ymin, xmin, ymax, xmax]


def _crop_sketch(png_bytes: bytes, bbox: list[int], padding: int = 12) -> bytes:
    """Crop a normalized sketch region from the original full-resolution PNG."""

    with Image.open(BytesIO(png_bytes)) as source:
        image = source.convert("RGB")
    try:
        width, height = image.size
        ymin, xmin, ymax, xmax = bbox
        left = max(0, int(xmin * width / 1000) - padding)
        top = max(0, int(ymin * height / 1000) - padding)
        right = min(width, math.ceil(xmax * width / 1000) + padding)
        bottom = min(height, math.ceil(ymax * height / 1000) + padding)
        with image.crop((left, top, right, bottom)) as crop:
            with BytesIO() as output:
                crop.save(output, format="PNG")
                return output.getvalue()
    finally:
        image.close()


async def store_sketch_crop(
    *,
    png_bytes: bytes,
    bbox: list[int],
    doc_id: str,
    page_number: int,
    block_index: int,
    storage: MinioStorageService,
) -> str:
    """Crop a sketch from the original page PNG and store it as a PNG object."""

    crop_bytes = await asyncio.to_thread(_crop_sketch, png_bytes, _clamp_bbox(bbox))
    crop_key = storage.crop_key(doc_id, page_number, block_index)
    return await asyncio.to_thread(
        storage.upload_bytes,
        crop_key,
        crop_bytes,
        "image/png",
    )


async def extract_page_blocks(
    *,
    png_bytes: bytes,
    page_id: str,
    doc_id: str,
    page_number: int,
    storage: MinioStorageService,
    provider_override: str | None = None,
) -> list[ExtractionBlock]:
    """Extract and hydrate ordered ORM blocks, storing image crops for sketches."""

    jpeg_b64 = await asyncio.to_thread(_prepare_jpeg_base64, png_bytes)
    extraction = await _extract_from_provider_order(jpeg_b64, provider_override)

    hydrated: list[ExtractionBlock] = []
    for order_index, block in enumerate(extraction.blocks):
        block_type = _BLOCK_TYPES[block.t]
        bbox = _clamp_bbox(block.b)
        crop_storage_key = None
        markdown_content = block.m
        if block_type == "diag" and not markdown_content.strip():
            block_type = "sketch"
        if block_type == "sketch":
            crop_storage_key = await store_sketch_crop(
                png_bytes=png_bytes,
                bbox=bbox,
                doc_id=doc_id,
                page_number=page_number,
                block_index=order_index,
                storage=storage,
            )
            markdown_content = ""

        hydrated.append(
            ExtractionBlock(
                page_id=page_id,
                order_index=order_index,
                block_type=block_type,
                bbox=bbox,
                markdown_content=markdown_content,
                crop_storage_key=crop_storage_key,
            )
        )
    return hydrated
