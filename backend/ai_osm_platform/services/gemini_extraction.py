from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from ai_osm_platform.core.config import GEMINI_API_KEY, GEMINI_MODEL
from ai_osm_platform.schemas.answer_evaluations import PageExtractionResponse

MAX_IMAGES_PER_REQUEST = 3


class GeminiExtractionError(Exception):
    pass


class GeminiConfigurationError(GeminiExtractionError):
    pass


class GeminiServiceUnavailableError(GeminiExtractionError):
    pass


def extract_page_texts(
    pages: list[tuple[int, bytes, str]],
) -> PageExtractionResponse:
    if not GEMINI_API_KEY:
        raise GeminiConfigurationError(
            "Google is not configured. Set GEMINI_API_KEY in the backend environment."
        )
    if not GEMINI_MODEL:
        raise GeminiConfigurationError("AI_OSM_GEMINI_MODEL cannot be empty.")
    if not 1 <= len(pages) <= MAX_IMAGES_PER_REQUEST:
        raise GeminiExtractionError(
            f"Extract between 1 and {MAX_IMAGES_PER_REQUEST} PDF pages per request."
        )

    page_numbers: list[int] = []
    contents: list[str | types.Part] = [
        (
            "Transcribe all answer text visible in the supplied answer-script "
            "pages. Preserve the original language, spelling, and paragraph "
            "breaks. Do not solve, grade, summarize, or infer missing content. "
            "Use [illegible] for text that cannot be read. The page number is "
            "provided before each image. Return only a JSON object with a "
            '"pages" array; each entry must have an integer "page_number" '
            'and a string "text". Include exactly one entry per supplied page.'
        )
    ]
    for page_number, data, content_type in pages:
        page_numbers.append(page_number)
        contents.extend(
            [
                f"Page number: {page_number}",
                types.Part.from_bytes(data=data, mime_type=content_type),
            ]
        )

    client = genai.Client(api_key=GEMINI_API_KEY)
    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=PageExtractionResponse,
                temperature=0,
            ),
        )
    except errors.APIError as error:
        status_code = error.code
        if status_code == 429 or (
            isinstance(status_code, int) and status_code >= 500
        ):
            raise GeminiServiceUnavailableError(
                "Google is temporarily unavailable. Please retry the affected pages."
            ) from error
        raise GeminiExtractionError(
            f"Google could not process the page images (HTTP {status_code})."
        ) from error
    finally:
        client.close()

    try:
        if not response.text:
            raise ValueError("Google returned no extraction text.")
        extracted = PageExtractionResponse.model_validate_json(response.text)
    except (TypeError, ValueError, ValidationError) as error:
        raise GeminiExtractionError(
            "Google returned extraction data in an unexpected format."
        ) from error

    returned_page_numbers = [page.page_number for page in extracted.pages]
    if (
        len(returned_page_numbers) != len(page_numbers)
        or set(returned_page_numbers) != set(page_numbers)
    ):
        raise GeminiExtractionError(
            "Google did not return text for every supplied page."
        )
    return extracted
