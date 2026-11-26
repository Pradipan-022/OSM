import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any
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
from ai_osm_platform.schemas.assessments import (
    GeneratedAnswerDocument,
    GeneratedQuestion,
    RubricCriterion,
    SourceRegion,
)
from ai_osm_platform.services.passwords import hash_password
from ai_osm_platform.services.gemini import (
    GeminiConfigurationError,
    GeminiServiceUnavailableError,
)
from ai_osm_platform.services.minio_storage import StorageError


class AssessmentFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "assessment-test.db"
        self.engine = create_engine(
            f"sqlite:///{database_path}",
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(connection, _record) -> None:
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
                "ai_osm_platform.services.assessments.store_object",
                side_effect=self.store_object,
            ),
            patch(
                "ai_osm_platform.services.assessments.read_object",
                side_effect=self.read_object,
            ),
            patch(
                "ai_osm_platform.services.assessments.remove_object",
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

    def store_object(self, key: str, data: bytes, _content_type: str) -> None:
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

    def activate_evaluator(
        self,
        headers: dict[str, str],
        email: str,
    ) -> dict[str, str]:
        invite = self.client.post(
            "/api/admin/evaluators",
            headers=headers,
            json={"email": email},
        )
        self.assertEqual(invite.status_code, 201, invite.text)
        activated = self.client.post(
            "/api/auth/activate",
            json={
                "email": email,
                "setup_code": invite.json()["setup_code"],
                "password": "assessment-test-password",
            },
        )
        self.assertEqual(activated.status_code, 200, activated.text)
        login = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": "assessment-test-password"},
        )
        self.assertEqual(login.status_code, 200, login.text)
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    def pdf_bytes(self) -> bytes:
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        output = BytesIO()
        writer.write(output)
        return output.getvalue()

    def create_assessment(
        self,
        headers: dict[str, str],
        variant_id: int,
    ) -> dict:
        response = self.client.post(
            "/api/assessments",
            headers=headers,
            data={
                "title": "Midterm paper",
                "variant_id": str(variant_id),
                "context_text": "Use the course conventions.",
            },
            files=[
                ("question_paper", ("questions.pdf", self.pdf_bytes(), "application/pdf")),
                ("context_files", ("notes.txt", b"Be concise.", "text/plain")),
            ],
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def generated_document(self) -> GeneratedAnswerDocument:
        return GeneratedAnswerDocument(
            questions=[
                GeneratedQuestion(
                    question_label="Question 1",
                    question_text="Explain the principle.",
                    answer_text="An editable reference answer.",
                    rubric=[
                        RubricCriterion(
                            criterion="Explains the principle",
                            marks=3,
                        )
                    ],
                    total_marks=5,
                    source_regions=[
                        SourceRegion(
                            page_number=1,
                            x=0.1,
                            y=0.2,
                            width=0.5,
                            height=0.2,
                        )
                    ],
                )
            ]
        )

    def test_assigned_evaluator_can_review_but_only_admin_can_publish(self) -> None:
        admin = self.admin_headers()
        subject = self.client.post(
            "/api/admin/subjects",
            headers=admin,
            json={"name": "Biology", "variants": ["A"]},
        )
        self.assertEqual(subject.status_code, 201, subject.text)
        variant_id = subject.json()["variants"][0]["id"]

        evaluator = self.activate_evaluator(admin, "biology-evaluator@example.com")
        assignment = self.client.post(
            "/api/admin/assignments",
            headers=admin,
            json={"evaluator_email": "biology-evaluator@example.com", "variant_id": variant_id},
        )
        self.assertEqual(assignment.status_code, 201, assignment.text)
        unassigned = self.activate_evaluator(admin, "unassigned-evaluator@example.com")

        assessment = self.create_assessment(evaluator, variant_id)
        assessment_id = assessment["id"]
        self.assertEqual(assessment["context_text"], "Use the course conventions.")
        self.assertEqual(len(assessment["assets"]), 2)

        forbidden = self.client.get(
            f"/api/assessments/{assessment_id}",
            headers=unassigned,
        )
        self.assertEqual(forbidden.status_code, 404)
        self.assertEqual(
            self.client.get("/api/assessments", headers=unassigned).json(),
            [],
        )

        with patch(
            "ai_osm_platform.services.assessments.generate_model_answers",
            side_effect=GeminiConfigurationError("Gemini is not configured."),
        ):
            unavailable = self.client.post(
                f"/api/assessments/{assessment_id}/generate",
                headers=evaluator,
            )
        self.assertEqual(unavailable.status_code, 503)

        paper_asset = next(asset for asset in assessment["assets"] if asset["role"] == "question_paper")
        paper_response = self.client.get(
            paper_asset["preview_url"],
            headers=evaluator,
        )
        self.assertEqual(paper_response.status_code, 200)
        self.assertEqual(paper_response.headers["content-type"], "application/pdf")

        with patch(
            "ai_osm_platform.services.assessments.generate_model_answers",
            return_value=self.generated_document(),
        ):
            generated = self.client.post(
                f"/api/assessments/{assessment_id}/generate",
                headers=evaluator,
            )
        self.assertEqual(generated.status_code, 201, generated.text)
        answer_set = generated.json()
        self.assertEqual(answer_set["status"], "draft")
        self.assertEqual(answer_set["context_text"], "Use the course conventions.")
        self.assertEqual(answer_set["items"][0]["source_regions"][0]["page_number"], 1)

        item = answer_set["items"][0]
        edited = self.client.put(
            f"/api/assessments/{assessment_id}/answer-sets/{answer_set['id']}",
            headers=evaluator,
            json={
                "items": [
                    {
                        "id": item["id"],
                        "answer_text": "Human-reviewed answer.",
                        "rubric": [{"criterion": "Accurate explanation", "marks": 5}],
                        "total_marks": 5,
                    }
                ]
            },
        )
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertEqual(edited.json()["status"], "draft")
        self.assertEqual(edited.json()["items"][0]["answer_text"], "Human-reviewed answer.")

        reviewed = self.client.post(
            f"/api/assessments/{assessment_id}/answer-sets/{answer_set['id']}/review",
            headers=evaluator,
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertEqual(reviewed.json()["status"], "reviewed")
        self.assertEqual(
            self.client.post(
                f"/api/assessments/{assessment_id}/answer-sets/{answer_set['id']}/publish",
                headers=evaluator,
            ).status_code,
            403,
        )

        published = self.client.post(
            f"/api/assessments/{assessment_id}/answer-sets/{answer_set['id']}/publish",
            headers=admin,
        )
        self.assertEqual(published.status_code, 200, published.text)
        self.assertEqual(published.json()["status"], "published")
        self.assertEqual(
            self.client.put(
                f"/api/assessments/{assessment_id}/answer-sets/{answer_set['id']}",
                headers=admin,
                json={
                    "items": [
                        {
                            "id": item["id"],
                            "answer_text": "Attempt to change a published answer.",
                            "rubric": [{"criterion": "Criterion", "marks": 5}],
                            "total_marks": 5,
                        }
                    ]
                },
            ).status_code,
            409,
        )

        with patch(
            "ai_osm_platform.services.assessments.generate_model_answers",
            return_value=self.generated_document(),
        ):
            second = self.client.post(
                f"/api/assessments/{assessment_id}/generate",
                headers=admin,
            )
        self.assertEqual(second.status_code, 201, second.text)
        second_id = second.json()["id"]
        second_item = second.json()["items"][0]
        self.assertEqual(second.json()["version"], 2)
        self.assertEqual(
            self.client.post(
                f"/api/assessments/{assessment_id}/answer-sets/{second_id}/review",
                headers=admin,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/api/assessments/{assessment_id}/answer-sets/{second_id}/publish",
                headers=admin,
            ).status_code,
            200,
        )
        detail = self.client.get(
            f"/api/assessments/{assessment_id}",
            headers=admin,
        ).json()
        self.assertEqual(detail["answer_sets"][0]["status"], "published")
        self.assertEqual(detail["answer_sets"][1]["status"], "superseded")
        self.assertNotEqual(second_item["id"], item["id"])
        self.client.delete(
            f"/api/admin/assignments/{assignment.json()['id']}",
            headers=admin,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/admin/subjects/{subject.json()['id']}",
                headers=admin,
            ).status_code,
            409,
        )

    def test_only_admins_can_delete_assessments_and_answer_sets(self) -> None:
        admin = self.admin_headers()
        subject = self.client.post(
            "/api/admin/subjects",
            headers=admin,
            json={"name": "Chemistry", "variants": ["A"]},
        )
        variant_id = subject.json()["variants"][0]["id"]
        evaluator = self.activate_evaluator(admin, "chemistry-evaluator@example.com")
        self.client.post(
            "/api/admin/assignments",
            headers=admin,
            json={
                "evaluator_email": "chemistry-evaluator@example.com",
                "variant_id": variant_id,
            },
        )

        assessment = self.create_assessment(admin, variant_id)
        assessment_id = assessment["id"]
        with patch(
            "ai_osm_platform.services.assessments.generate_model_answers",
            return_value=self.generated_document(),
        ):
            generated = self.client.post(
                f"/api/assessments/{assessment_id}/generate",
                headers=admin,
            )
        self.assertEqual(generated.status_code, 201, generated.text)
        answer_set_id = generated.json()["id"]

        answer_set_url = (
            f"/api/assessments/{assessment_id}/answer-sets/{answer_set_id}"
        )
        self.assertEqual(
            self.client.delete(answer_set_url, headers=evaluator).status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/assessments/{assessment_id}",
                headers=evaluator,
            ).status_code,
            403,
        )

        self.assertEqual(
            self.client.post(
                f"{answer_set_url}/review",
                headers=admin,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"{answer_set_url}/publish",
                headers=admin,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.delete(answer_set_url, headers=admin).status_code,
            204,
        )
        self.assertEqual(
            self.client.get(
                f"/api/assessments/{assessment_id}",
                headers=admin,
            ).json()["answer_sets"],
            [],
        )
        with patch(
            "ai_osm_platform.services.assessments.generate_model_answers",
            return_value=self.generated_document(),
        ):
            generated = self.client.post(
                f"/api/assessments/{assessment_id}/generate",
                headers=admin,
            )
        self.assertEqual(generated.status_code, 201, generated.text)

        deleted = self.client.delete(
            f"/api/assessments/{assessment_id}",
            headers=admin,
        )
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertEqual(
            deleted.json()["storage_cleanup_complete"],
            True,
        )
        self.assertEqual(self.objects, {})
        self.assertEqual(self.client.get("/api/assessments", headers=admin).json(), [])
        self.assertEqual(
            self.client.get(
                f"/api/assessments/{assessment_id}",
                headers=admin,
            ).status_code,
            404,
        )

    def test_assessment_delete_reports_storage_cleanup_failure(self) -> None:
        admin = self.admin_headers()
        subject = self.client.post(
            "/api/admin/subjects",
            headers=admin,
            json={"name": "Physics", "variants": ["A"]},
        )
        assessment = self.create_assessment(
            admin,
            subject.json()["variants"][0]["id"],
        )
        failed_once = False

        def fail_first_removal(key: str) -> None:
            nonlocal failed_once
            if not failed_once:
                failed_once = True
                raise StorageError("Storage unavailable.")
            self.remove_object(key)

        with self.assertLogs(
            "ai_osm_platform.services.assessments",
            level="ERROR",
        ):
            with patch(
                "ai_osm_platform.services.assessments.remove_object",
                side_effect=fail_first_removal,
            ):
                deleted = self.client.delete(
                    f"/api/assessments/{assessment['id']}",
                    headers=admin,
                )

        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertFalse(deleted.json()["storage_cleanup_complete"])
        self.assertEqual(
            self.client.get(
                f"/api/assessments/{assessment['id']}",
                headers=admin,
            ).status_code,
            404,
        )
        self.assertEqual(len(self.objects), 1)

    def test_temporary_gemini_outage_returns_service_unavailable(self) -> None:
        admin = self.admin_headers()
        subject = self.client.post(
            "/api/admin/subjects",
            headers=admin,
            json={"name": "Mathematics", "variants": ["A"]},
        )
        assessment = self.create_assessment(
            admin,
            subject.json()["variants"][0]["id"],
        )
        message = (
            "Gemini is temporarily unavailable due to high demand. "
            "Please try again shortly."
        )
        with patch(
            "ai_osm_platform.services.assessments.generate_model_answers",
            side_effect=GeminiServiceUnavailableError(message),
        ):
            response = self.client.post(
                f"/api/assessments/{assessment['id']}/generate",
                headers=admin,
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], message)

    def test_invalid_generated_coordinates_are_ignored(self) -> None:
        from ai_osm_platform.services.gemini import _valid_regions

        valid = SourceRegion(page_number=1, x=0.2, y=0.2, width=0.2, height=0.2)
        out_of_bounds = SourceRegion(page_number=2, x=0.9, y=0.1, width=0.2, height=0.2)
        not_finite = SourceRegion(page_number=1, x=float("nan"), y=0.1, width=0.2, height=0.2)
        regions = _valid_regions([valid, out_of_bounds, not_finite], page_count=1)
        self.assertEqual(regions, [valid])

    def test_text_file_cannot_be_used_as_question_paper(self) -> None:
        admin = self.admin_headers()
        subject = self.client.post(
            "/api/admin/subjects",
            headers=admin,
            json={"name": "History", "variants": ["A"]},
        )
        variant_id = subject.json()["variants"][0]["id"]
        response = self.client.post(
            "/api/assessments",
            headers=admin,
            data={"title": "History paper", "variant_id": str(variant_id)},
            files={
                "question_paper": (
                    "paper.txt",
                    b"Question text",
                    "text/plain",
                )
            },
        )
        self.assertEqual(response.status_code, 422, response.text)

    def test_gemini_receives_source_files_and_invalid_boxes_are_omitted(self) -> None:
        pdf = self.pdf_bytes()
        asset = SimpleNamespace(
            role="question_paper",
            original_filename="paper.pdf",
            content_type="application/pdf",
            object_key="question-paper-key",
            preview_object_key=None,
            preview_content_type="application/pdf",
        )
        remote_file = SimpleNamespace(name="files/test-file", uri="gs://test-file")
        from google.genai import _interactions_errors

        overloaded = _interactions_errors.InternalServerError(
            "Gemini is temporarily overloaded.",
            response=SimpleNamespace(
                request=SimpleNamespace(),
                status_code=503,
            ),
            body={"error": {"code": 503}},
        )
        generated_json = json.dumps(
            {
                "questions": [
                    {
                        "question_label": "Question 1",
                        "question_text": "Explain the principle.",
                        "answer_text": "A generated answer.",
                        "rubric": [{"criterion": "Explanation", "marks": 2}],
                        "total_marks": 2,
                        "source_regions": [
                            {
                                "page_number": 2,
                                "x": 0.1,
                                "y": 0.1,
                                "width": 0.3,
                                "height": 0.2,
                            }
                        ],
                    }
                ]
            }
        )
        fake_client = SimpleNamespace(
            files=SimpleNamespace(
                upload=lambda **_kwargs: remote_file,
                delete=Mock(),
            ),
            interactions=SimpleNamespace(
                create=Mock(
                    side_effect=[
                        overloaded,
                        SimpleNamespace(output_text=generated_json),
                    ]
                )
            ),
        )
        with (
            patch("ai_osm_platform.services.gemini.GEMINI_API_KEY", "test-key"),
            patch("ai_osm_platform.services.gemini.genai.Client", return_value=fake_client),
            patch("ai_osm_platform.services.gemini.read_object", return_value=pdf),
            patch("ai_osm_platform.services.gemini.time.sleep") as sleep,
        ):
            from ai_osm_platform.services.gemini import generate_model_answers

            generated = generate_model_answers([asset], "Use course notes.")

        self.assertEqual(generated.questions[0].source_regions, [])
        fake_client.files.delete.assert_called_once_with(name="files/test-file")
        self.assertEqual(fake_client.interactions.create.call_count, 2)
        sleep.assert_called_once_with(1)
        request = fake_client.interactions.create.call_args.kwargs
        self.assertEqual(request["input"][1]["type"], "document")
        self.assertEqual(request["input"][1]["uri"], "gs://test-file")
        response_schema = request["response_format"]["schema"]

        def has_size_or_range_constraints(value: Any) -> bool:
            constraints = {
                "exclusiveMaximum",
                "exclusiveMinimum",
                "maxItems",
                "maxLength",
                "maximum",
                "minItems",
                "minLength",
                "minimum",
            }
            if isinstance(value, dict):
                return bool(constraints.intersection(value)) or any(
                    has_size_or_range_constraints(child)
                    for child in value.values()
                )
            if isinstance(value, list):
                return any(has_size_or_range_constraints(child) for child in value)
            return False

        self.assertFalse(has_size_or_range_constraints(response_schema))

        fake_client.interactions.create.reset_mock()
        fake_client.interactions.create.side_effect = [
            overloaded,
            overloaded,
            overloaded,
        ]
        with (
            patch("ai_osm_platform.services.gemini.GEMINI_API_KEY", "test-key"),
            patch("ai_osm_platform.services.gemini.genai.Client", return_value=fake_client),
            patch("ai_osm_platform.services.gemini.read_object", return_value=pdf),
            patch("ai_osm_platform.services.gemini.time.sleep") as retry_sleep,
        ):
            with self.assertRaises(GeminiServiceUnavailableError) as raised:
                generate_model_answers([asset], "Use course notes.")

        self.assertIn("temporarily unavailable", str(raised.exception))
        self.assertEqual(fake_client.interactions.create.call_count, 3)
        self.assertEqual(
            [call.args[0] for call in retry_sleep.call_args_list],
            [1, 2],
        )


if __name__ == "__main__":
    unittest.main()
