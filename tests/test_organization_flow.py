import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from ai_osm_platform.core.config import ADMIN_EMAIL, ADMIN_PASSWORD
from ai_osm_platform.db.base import Base
from ai_osm_platform.db.models import User
from ai_osm_platform.db.session import get_db
from ai_osm_platform.main import app
from ai_osm_platform.services.passwords import hash_password


class OrganizationFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "test.db"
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

    def tearDown(self) -> None:
        self.client.close()
        app.dependency_overrides.pop(get_db, None)
        self.engine.dispose()
        self.temporary_directory.cleanup()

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
        password: str,
    ) -> str:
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
                "password": password,
            },
        )
        self.assertEqual(activated.status_code, 200, activated.text)
        login = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )
        self.assertEqual(login.status_code, 200, login.text)
        return login.json()["access_token"]

    def test_profile_variants_and_shared_assignments_with_soft_deactivation(self) -> None:
        headers = self.admin_headers()
        profile = self.client.put(
            "/api/admin/profile",
            headers=headers,
            json={"name": "Example University"},
        )
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertEqual(profile.json()["name"], "Example University")

        subject = self.client.post(
            "/api/admin/subjects",
            headers=headers,
            json={"name": "Physics", "variants": ["a", "b"]},
        )
        self.assertEqual(subject.status_code, 201, subject.text)
        subject_data = subject.json()
        self.assertEqual(
            [variant["code"] for variant in subject_data["variants"]],
            ["A", "B"],
        )
        variant_id = subject_data["variants"][0]["id"]

        emails = ["physics-eva-one@example.com", "physics-eva-two@example.com"]
        evaluator_tokens = [
            self.activate_evaluator(headers, email, f"password-{index}-long")
            for index, email in enumerate(emails)
        ]
        assignment_ids = []
        for email in emails:
            assignment = self.client.post(
                "/api/admin/assignments",
                headers=headers,
                json={"evaluator_email": email, "variant_id": variant_id},
            )
            self.assertEqual(assignment.status_code, 201, assignment.text)
            assignment_ids.append(assignment.json()["id"])

        listed = self.client.get("/api/admin/assignments", headers=headers)
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertEqual(
            sum(row["variant_id"] == variant_id for row in listed.json()),
            2,
        )

        mine = self.client.get(
            "/api/evaluators/assignments",
            headers={"Authorization": f"Bearer {evaluator_tokens[0]}"},
        )
        self.assertEqual(mine.status_code, 200, mine.text)
        self.assertEqual(mine.json()[0]["subject_name"], "Physics")

        removed = self.client.delete(
            f"/api/admin/evaluators/{emails[0]}",
            headers=headers,
        )
        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertFalse(removed.json()["is_active"])
        self.assertEqual(
            self.client.get(
                "/api/evaluators/assignments",
                headers={"Authorization": f"Bearer {evaluator_tokens[0]}"},
            ).status_code,
            401,
        )
        retained = self.client.get("/api/admin/assignments", headers=headers)
        self.assertEqual(len(retained.json()), 2)
        self.assertFalse(
            next(
                row for row in retained.json()
                if row["evaluator_email"] == emails[0]
            )["evaluator_active"]
        )

        reactivated = self.client.post(
            "/api/admin/evaluators",
            headers=headers,
            json={"email": emails[0]},
        )
        self.assertEqual(reactivated.status_code, 201, reactivated.text)
        self.assertTrue(reactivated.json()["is_active"])
        self.assertIsNone(reactivated.json()["setup_code"])

        for assignment_id in assignment_ids:
            deleted = self.client.delete(
                f"/api/admin/assignments/{assignment_id}",
                headers=headers,
            )
            self.assertEqual(deleted.status_code, 204, deleted.text)
        self.assertEqual(
            self.client.delete(
                f"/api/admin/subjects/{subject_data['id']}",
                headers=headers,
            ).status_code,
            204,
        )

    def test_rejects_duplicate_and_blank_variant_codes(self) -> None:
        headers = self.admin_headers()
        invalid = self.client.post(
            "/api/admin/subjects",
            headers=headers,
            json={"name": "Chemistry", "variants": ["A", "a"]},
        )
        self.assertEqual(invalid.status_code, 422)

        subject = self.client.post(
            "/api/admin/subjects",
            headers=headers,
            json={"name": "Chemistry", "variants": ["A"]},
        )
        self.assertEqual(subject.status_code, 201, subject.text)
        duplicate = self.client.post(
            f"/api/admin/subjects/{subject.json()['id']}/variants",
            headers=headers,
            json={"code": " a "},
        )
        self.assertEqual(duplicate.status_code, 409)

        removed = self.client.delete(
            f"/api/admin/subjects/{subject.json()['id']}",
            headers=headers,
        )
        self.assertEqual(removed.status_code, 204)


if __name__ == "__main__":
    unittest.main()
