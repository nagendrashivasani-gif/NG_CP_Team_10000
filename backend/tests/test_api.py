import os
os.environ["SKILL_ORBIT_FORCE_SQLITE"] = "1"

from fastapi.testclient import TestClient
from app.main import app


def test_health_and_seeded_opportunities():
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"

        opps = client.get("/api/opportunities")
        assert opps.status_code == 200
        data = opps.json()
        assert len(data) >= 10
        assert all(item["approval_status"] == "Approved" for item in data)


def _get_admin_headers():
    import app.database as db_mod
    from app.auth import create_session, hash_password

    with db_mod.db_session() as conn:
        row = conn.execute("SELECT id FROM users WHERE email = 'admin_test@skillorbit.local'").fetchone()
        if not row:
            conn.execute(
                "INSERT INTO users (full_name, mobile, email, role, password_hash, created_at, updated_at) "
                "VALUES ('Admin Test', '9999999900', 'admin_test@skillorbit.local', 'admin', ?, '2026-12-17', '2026-12-17')",
                (hash_password("Pass@123"),),
            )
            row = conn.execute("SELECT id FROM users WHERE email = 'admin_test@skillorbit.local'").fetchone()
        adm_tok = create_session(conn, row["id"])
    return {"Authorization": f"Bearer {adm_tok}"}


def test_blocks_third_party_sources():
    with TestClient(app) as client:
        adm_hdr = _get_admin_headers()
        res = client.post(
            "/api/opportunities",
            json={
                "title": "Fake Telegram Internship",
                "organization": "Unknown",
                "official_registration_url": "https://t.me/fake_jobs",
                "source_url": "https://t.me/fake_jobs",
            },
            headers=adm_hdr,
        )
        assert res.status_code == 400


def test_admin_approval_and_exports():
    import uuid

    with TestClient(app) as client:
        adm_hdr = _get_admin_headers()

        pending = client.get("/api/opportunities?approval_status=Pending", headers=adm_hdr).json()
        if not pending:
            uid = uuid.uuid4().hex[:6]
            created = client.post(
                "/api/opportunities",
                json={
                    "title": f"Test Pending Program {uid}",
                    "organization": "Google",
                    "official_registration_url": f"https://careers.google.com/students/{uid}",
                    "source_url": "https://careers.google.com/students/",
                },
                headers=adm_hdr,
            )
            assert created.status_code == 201
            target_id = created.json()["opportunity_id"]
        else:
            target_id = pending[0]["opportunity_id"]

        approved = client.post(f"/api/opportunities/{target_id}/approve", json={"admin_notes": "Verified"}, headers=adm_hdr)
        assert approved.status_code == 200
        assert approved.json()["approval_status"] == "Approved"

        csv_res = client.get("/api/export/csv")
        assert csv_res.status_code == 200
        assert "Opportunity ID,Title,Organization" in csv_res.text

        json_res = client.get("/api/export/json")
        assert json_res.status_code == 200
        assert isinstance(json_res.json(), list)

        engine_res = client.post("/api/engine/run?crawl_live=false", headers=adm_hdr)
        assert engine_res.status_code == 200
        assert "Checked" in engine_res.json()["summary"]


def test_student_auth_achievements_and_registration():
    import uuid
    unique_email = f"test_{uuid.uuid4().hex[:8]}@college.edu"
    with TestClient(app) as client:
        # 1. Signup
        signup_res = client.post(
            "/api/auth/signup",
            json={
                "full_name": "Priya Nair",
                "mobile": "9876501234",
                "email": unique_email,
                "college_name": "IIT Madras",
                "password": "StrongPassword123",
            },
        )
        assert signup_res.status_code == 201
        token = signup_res.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 2. Create & list achievement
        ach_res = client.post(
            "/api/achievements",
            headers=headers,
            json={
                "title": "Smart India Hackathon Finalist",
                "organization": "Ministry of Education",
                "description": "Built an AI accessibility tool.",
                "achievement_date": "2026-11-20",
                "skills": ["Python", "AI"],
            },
        )
        assert ach_res.status_code == 201
        ach_id = ach_res.json()["id"]

        list_ach = client.get("/api/achievements", headers=headers)
        assert list_ach.status_code == 200
        assert any(a["id"] == ach_id for a in list_ach.json())

        # 3. Register for an opportunity & prevent duplicate
        reg_res = client.post(
            "/api/registrations",
            headers=headers,
            json={
                "opportunity_id": "SKO-0001",
                "full_name": "Priya Nair",
                "mobile": "9876501234",
                "email": unique_email,
                "college_name": "IIT Madras",
            },
        )
        assert reg_res.status_code == 201

        dup_res = client.post(
            "/api/registrations",
            headers=headers,
            json={
                "opportunity_id": "SKO-0001",
                "full_name": "Priya Nair",
                "mobile": "9876501234",
                "email": unique_email,
                "college_name": "IIT Madras",
            },
        )
        assert dup_res.status_code == 409

        # 4. Companies spotlight
        comp_res = client.get("/api/companies")
        assert comp_res.status_code == 200
        assert len(comp_res.json()) >= 5

        # 5. Pagination on opportunities
        paged = client.get("/api/opportunities?limit=3&offset=0")
        assert paged.status_code == 200
        assert len(paged.json()) <= 3

        # 6. Upload MIME validation
        bad_upload = client.post(
            "/api/achievements",
            headers=headers,
            json={
                "title": "Bad Upload",
                "organization": "Test",
                "certificate_url": "data:text/html;base64,PHNjcmlwdD4=",
            },
        )
        assert bad_upload.status_code == 400
