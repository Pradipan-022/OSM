import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from ai_osm_platform.core.config import ADMIN_EMAIL, ADMIN_PASSWORD
from ai_osm_platform.db.base import Base
from ai_osm_platform.db.models import User
from ai_osm_platform.db.session import get_db
from ai_osm_platform.main import app
from ai_osm_platform.schemas.answer_evaluations import (
    ExtractedPageText,
    PageExtractionResponse,
)
from ai_osm_platform.services.groq_extraction import (
    GroqExtractionError,
    extract_page_texts,
)
from ai_osm_platform.services.gemini_extraction import (
    GeminiExtractionError,
    extract_page_texts as extract_page_texts_with_google,
)
from ai_osm_platform.services.passwords import hash_password


class AnswerEvaluationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "answer-evaluation.db"
        self.engine = create_engine(
            f"sqlite:///{database_path}",
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(connection, _) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(bind=self.engine)
        self.session_factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
        )
        with self.session_factory() as db:
            db.add(
                User(
                    email=ADMIN_EMAIL,
                    role="admin",
                    password_hash=hash_password(ADMIN_PASSWORD),
                )
            )
            db.commit()

        def override_get_db():
            with self.session_factory() as db:
                yield db

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)
        self.objects: dict[str, bytes] = {}
        self.storage_patches = [
            patch(
                "ai_osm_platform.services.answer_evaluations.store_object",
                side_effect=self.store_object,
            ),
            patch(
                "ai_osm_platform.services.answer_evaluations.read_object",
                side_effect=self.read_object,
            ),
            patch(
                "ai_osm_platform.services.answer_evaluations.remove_object",
                side_effect=self.remove_object,
            ),
        ]
        for storage_patch in self.storage_patches:
            storage_patch.start()

    def tearDown(self) -> None:
        for storage_patch in self.storage_patches:
            storage_patch.stop()
        self.client.close()
        app.dependency_overrides.pop(get_db, None)
        self.engine.dispose()
        self.temporary_directory.cleanup()

    def store_object(self, key: str, data: bytes, _) -> None:
        self.objects[key] = data

    def read_object(self, key: str) -> bytes:
        return self.objects[key]

    def remove_object(self, key: str) -> None:
        self.objects.pop(key, None)

    def admin_headers(self) -> dict[str, str]:
        response = self.client.post(
            "/api/auth/login",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def pdf_bytes(self) -> bytes:
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        output = BytesIO()
        writer.write(output)
        return output.getvalue()

    def test_answer_evaluation_routes_require_admin_authentication(self) -> None:
        response = self.client.get("/api/admin/answer-evaluations")
        self.assertEqual(response.status_code, 401, response.text)

    def test_extraction_endpoint_accepts_valid_page_batch_for_admin(self) -> None:
        headers = self.admin_headers()
        expected = PageExtractionResponse(
            pages=[
                ExtractedPageText(page_number=1, text="First page."),
                ExtractedPageText(page_number=2, text="Second page."),
            ]
        )
        files = [
            ("page_images", (f"page-{number}.jpg", b"\xff\xd8\xffimage", "image/jpeg"))
            for number in (1, 2)
        ]
        with patch(
            "ai_osm_platform.api.endpoints.v1.answer_evaluations.extract_page_texts",
            return_value=expected,
        ) as extract:
            response = self.client.post(
                "/api/admin/answer-evaluations/extract",
                headers=headers,
                data={"page_numbers": ["1", "2"]},
                files=files,
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["pages"][1]["text"], "Second page.")
        pages = extract.call_args.args[0]
        self.assertEqual([page[0] for page in pages], [1, 2])
        self.assertEqual([page[2] for page in pages], ["image/jpeg", "image/jpeg"])

    def test_extraction_endpoint_uses_selected_google_provider(self) -> None:
        headers = self.admin_headers()
        expected = PageExtractionResponse(
            pages=[ExtractedPageText(page_number=1, text="Google transcription.")]
        )
        with patch(
            "ai_osm_platform.api.endpoints.v1.answer_evaluations.extract_page_texts_with_google",
            return_value=expected,
        ) as extract:
            response = self.client.post(
                "/api/admin/answer-evaluations/extract",
                headers=headers,
                data={"page_numbers": ["1"], "provider": "google"},
                files=[
                    ("page_images", ("page-1.jpg", b"\xff\xd8\xffimage", "image/jpeg"))
                ],
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["pages"][0]["text"], "Google transcription.")
        extract.assert_called_once()

    def test_extraction_endpoint_rejects_too_many_pages_without_provider_call(self) -> None:
        headers = self.admin_headers()
        files = [
            ("page_images", (f"page-{number}.jpg", b"\xff\xd8\xffimage", "image/jpeg"))
            for number in range(1, 5)
        ]
        with patch(
            "ai_osm_platform.api.endpoints.v1.answer_evaluations.extract_page_texts"
        ) as extract:
            response = self.client.post(
                "/api/admin/answer-evaluations/extract",
                headers=headers,
                data={"page_numbers": ["1", "2", "3", "4"]},
                files=files,
            )

        self.assertEqual(response.status_code, 422, response.text)
        extract.assert_not_called()

    def test_approval_persists_transcription_and_pdf_for_history(self) -> None:
        headers = self.admin_headers()
        pdf = self.pdf_bytes()
        response = self.client.post(
            "/api/admin/answer-evaluations",
            headers=headers,
            data={"extracted_text": "  Reviewed answer text.  "},
            files={"pdf": ("answers.pdf", pdf, "application/pdf")},
        )

        self.assertEqual(response.status_code, 201, response.text)
        evaluation = response.json()
        self.assertEqual(evaluation["extracted_text"], "Reviewed answer text.")
        self.assertEqual(evaluation["page_count"], 1)

        history = self.client.get(
            "/api/admin/answer-evaluations",
            headers=headers,
        )
        self.assertEqual(history.status_code, 200, history.text)
        self.assertEqual(history.json()[0]["id"], evaluation["id"])

        content = self.client.get(
            f"/api/admin/answer-evaluations/{evaluation['id']}/content",
            headers=headers,
        )
        self.assertEqual(content.status_code, 200, content.text)
        self.assertEqual(content.content, pdf)

    def test_groq_extraction_sends_json_mode_and_validates_page_numbers(self) -> None:
        response = Mock(status_code=200)
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {"pages": [{"page_number": 4, "text": "Transcribed answer."}]}
                        )
                    }
                }
            ]
        }
        with (
            patch("ai_osm_platform.services.groq_extraction.GROQ_API_KEY", "test-key"),
            patch(
                "ai_osm_platform.services.groq_extraction.GROQ_MODEL",
                "qwen/qwen3.8-27b",
            ),
            patch("ai_osm_platform.services.groq_extraction.httpx.post", return_value=response) as post,
        ):
            result = extract_page_texts([(4, b"\xff\xd8\xffimage", "image/jpeg")])

        self.assertEqual(result.pages[0].text, "Transcribed answer.")
        request = post.call_args.kwargs
        self.assertEqual(request["headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(request["json"]["response_format"], {"type": "json_object"})
        self.assertEqual(request["json"]["model"], "qwen/qwen3.8-27b")

    def test_groq_extraction_rejects_unexpected_page_numbers(self) -> None:
        response = Mock(status_code=200)
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {"pages": [{"page_number": 5, "text": "Wrong page."}]}
                        )
                    }
                }
            ]
        }
        with (
            patch("ai_osm_platform.services.groq_extraction.GROQ_API_KEY", "test-key"),
            patch("ai_osm_platform.services.groq_extraction.httpx.post", return_value=response),
        ):
            with self.assertRaises(GroqExtractionError):
                extract_page_texts([(4, b"\xff\xd8\xffimage", "image/jpeg")])

    def test_google_extraction_uses_configured_gemma_model_and_validates_pages(self) -> None:
        response = Mock(text=json.dumps({
            "pages": [{"page_number": 4, "text": "Transcribed answer."}]
        }))
        with (
            patch(
                "ai_osm_platform.services.gemini_extraction.GEMINI_API_KEY",
                "test-key",
            ),
            patch(
                "ai_osm_platform.services.gemini_extraction.GEMINI_MODEL",
                "gemma-4-31b-it",
            ),
            patch(
                "ai_osm_platform.services.gemini_extraction.genai.Client"
            ) as client,
        ):
            client.return_value.models.generate_content.return_value = response
            result = extract_page_texts_with_google(
                [(4, b"\xff\xd8\xffimage", "image/jpeg")]
            )

        self.assertEqual(result.pages[0].text, "Transcribed answer.")
        request = client.return_value.models.generate_content.call_args.kwargs
        self.assertEqual(request["model"], "gemma-4-31b-it")
        self.assertEqual(
            request["config"].response_mime_type,
            "application/json",
        )
        client.return_value.close.assert_called_once_with()

    def test_google_extraction_rejects_unexpected_page_numbers(self) -> None:
        response = Mock(text=json.dumps({
            "pages": [{"page_number": 5, "text": "Wrong page."}]
        }))
        with (
            patch(
                "ai_osm_platform.services.gemini_extraction.GEMINI_API_KEY",
                "test-key",
            ),
            patch(
                "ai_osm_platform.services.gemini_extraction.genai.Client"
            ) as client,
        ):
            client.return_value.models.generate_content.return_value = response
            with self.assertRaises(GeminiExtractionError):
                extract_page_texts_with_google(
                    [(4, b"\xff\xd8\xffimage", "image/jpeg")]
                )


if __name__ == "__main__":
    unittest.main()
