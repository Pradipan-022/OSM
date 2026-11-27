import base64

import httpx
from pydantic import ValidationError

from ai_osm_platform.core.config import GROQ_API_KEY, GROQ_MODEL
from ai_osm_platform.schemas.answer_evaluations import PageExtractionResponse

GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_IMAGES_PER_REQUEST = 3


class GroqExtractionError(Exception):
    pass


class GroqConfigurationError(GroqExtractionError):
    pass


class GroqServiceUnavailableError(GroqExtractionError):
    pass


def extract_page_texts(
    pages: list[tuple[int, bytes, str]],
) -> PageExtractionResponse:
    if not GROQ_API_KEY:
        raise GroqConfigurationError(
            "Groq is not configured. Set GROQ_API_KEY in the backend environment."
        )
    if not GROQ_MODEL:
        raise GroqConfigurationError("AI_OSM_GROQ_MODEL cannot be empty.")
    if not 1 <= len(pages) <= MAX_IMAGES_PER_REQUEST:
        raise GroqExtractionError(
            f"Extract between 1 and {MAX_IMAGES_PER_REQUEST} PDF pages per request."
        )

    content: list[dict[str, object]] = [
        {
            "type": "text",
            "text": (
                "Transcribe all answer text visible in the supplied answer-script "
                "pages. Preserve the original language, spelling, and paragraph "
                "breaks. Do not solve, grade, summarize, or infer missing content. "
                "Use [illegible] for text that cannot be read. The page number is "
                "provided before each image. Return only a JSON object with a "
                '"pages" array; each entry must have an integer "page_number" '
                'and a string "text". Include exactly one entry per supplied page.'
            ),
        }
    ]
    page_numbers: list[int] = []
    for page_number, data, content_type in pages:
        page_numbers.append(page_number)
        encoded = base64.b64encode(data).decode("ascii")
        content.extend(
            [
                {"type": "text", "text": f"Page number: {page_number}"},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{content_type};base64,{encoded}",
                    },
                },
            ]
        )

    try:
        response = httpx.post(
            GROQ_CHAT_COMPLETIONS_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            json={
                "model": GROQ_MODEL,
                "messages": [{"role": "user", "content": content}],
                "response_format": {"type": "json_object"},
                "temperature": 0,
                "max_completion_tokens": 8192,
            },
            timeout=120,
        )
    except httpx.TimeoutException as error:
        raise GroqServiceUnavailableError(
            "Groq extraction timed out. Please retry the affected pages."
        ) from error
    except httpx.RequestError as error:
        raise GroqServiceUnavailableError(
            "Groq could not be reached. Please retry the affected pages."
        ) from error

    if response.status_code in {401, 403}:
        raise GroqConfigurationError(
            "Groq rejected the API key or the configured model is not available."
        )
    if response.status_code == 429 or response.status_code >= 500:
        raise GroqServiceUnavailableError(
            "Groq is temporarily unavailable. Please retry the affected pages."
        )
    if response.status_code >= 400:
        raise GroqExtractionError(
            f"Groq could not process the page images (HTTP {response.status_code})."
        )

    try:
        response_body = response.json()
        output_text = response_body["choices"][0]["message"]["content"]
        if not isinstance(output_text, str):
            raise TypeError("Groq returned a non-text response.")
        extracted = PageExtractionResponse.model_validate_json(output_text)
    except (IndexError, KeyError, TypeError, ValueError, ValidationError) as error:
        raise GroqExtractionError(
            "Groq returned extraction data in an unexpected format."
        ) from error

    returned_page_numbers = [page.page_number for page in extracted.pages]
    if (
        len(returned_page_numbers) != len(page_numbers)
        or set(returned_page_numbers) != set(page_numbers)
    ):
        raise GroqExtractionError(
            "Groq did not return text for every supplied page."
        )
    return extracted
