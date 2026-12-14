"""End-to-end tests for Achievements & Certifications."""

from __future__ import annotations

import io
from pathlib import Path

from app.models.achievement import list_achievements_for_user
from app.models.user import get_user_by_email
from tests.conftest import register_and_login


def test_create_display_edit_delete_and_public_view(app, client):
    register_and_login(client, "Priya Nair", "priya@campus.edu")

    with app.app_context():
        priya_id = int(get_user_by_email("priya@campus.edu")["id"])

    # Empty state on own profile
    empty_profile = client.get(f"/profile/{priya_id}")
    assert empty_profile.status_code == 200
    assert b"No achievements added yet." in empty_profile.data
    assert b"Add Achievement" in empty_profile.data

    # Create achievement with valid PDF certificate + credential URL
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
    resp = client.post(
        "/achievements/add",
        data={
            "title": "Python Programming Certification",
            "type": "Certification",
            "issuing_organization": "Coursera",
            "issue_date": "2026-08",
            "description": "Completed 5-course Python specialization.",
            "credential_id": "COURSERA-1234",
            "credential_url": "https://coursera.org/verify/1234",
            "certificate_file": (io.BytesIO(pdf_bytes), "python_cert.pdf"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Python Programming Certification" in resp.data
    assert b"Coursera" in resp.data
    assert b"View Credential" in resp.data
    assert b"View Certificate" in resp.data
    assert b"Credential link provided" in resp.data
    # Must NOT label self-uploaded credentials as Verified
    assert b">Verified<" not in resp.data

    with app.app_context():
        items = list_achievements_for_user(priya_id)
        assert len(items) == 1
        ach_id = int(items[0]["id"])
        stored_file = items[0]["file_path"]
        assert stored_file.endswith(".pdf")
        assert (Path(app.config["UPLOAD_FOLDER"]) / stored_file).is_file()

    # Create minimal achievement (missing optional fields)
    min_resp = client.post(
        "/achievements/add",
        data={"title": "Campus Hackathon Finalist", "type": "Hackathon"},
        follow_redirects=True,
    )
    assert min_resp.status_code == 200
    assert b"Campus Hackathon Finalist" in min_resp.data

    # Edit achievement
    edit_resp = client.post(
        f"/achievements/{ach_id}/edit",
        data={
            "title": "Advanced Python Certification",
            "type": "Certification",
            "issuing_organization": "Coursera & University",
            "issue_date": "2026-09",
            "description": "Updated description.",
            "credential_id": "COURSERA-1234",
            "credential_url": "https://coursera.org/verify/1234",
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    assert b"Advanced Python Certification" in edit_resp.data

    # Another student views Priya's public profile and certificate, cannot edit/delete
    client.post("/auth/logout")
    register_and_login(client, "Viewer Student", "viewer@campus.edu")

    public_profile = client.get(f"/profile/{priya_id}")
    assert public_profile.status_code == 200
    assert b"Advanced Python Certification" in public_profile.data
    assert b"View Credential" in public_profile.data
    assert b"View Certificate" in public_profile.data
    assert b"Add Achievement" not in public_profile.data
    assert f"/achievements/{ach_id}/edit".encode() not in public_profile.data

    # Viewer can open permitted certificate attachment
    cert_resp = client.get(f"/achievements/file/{ach_id}")
    assert cert_resp.status_code == 200
    assert cert_resp.data.startswith(b"%PDF-")
    assert cert_resp.headers.get("X-Content-Type-Options") == "nosniff"

    # Viewer is blocked (403) from editing or deleting Priya's achievement
    assert client.get(f"/achievements/{ach_id}/edit").status_code == 403
    assert client.post(f"/achievements/{ach_id}/delete").status_code == 403

    # Owner deletes achievement and file is removed from disk
    client.post("/auth/logout")
    client.post("/auth/login", data={"email": "priya@campus.edu", "password": "Password123!"})
    del_resp = client.post(f"/achievements/{ach_id}/delete", follow_redirects=True)
    assert del_resp.status_code == 200
    assert b"Achievement deleted." in del_resp.data
    assert not (Path(app.config["UPLOAD_FOLDER"]) / stored_file).exists()


def test_rejects_invalid_urls_and_spoofed_file_uploads(client):
    register_and_login(client, "Security Tester", "sec@campus.edu")

    # Reject javascript: URL
    bad_url = client.post(
        "/achievements/add",
        data={
            "title": "XSS Attempt",
            "type": "Other",
            "credential_url": "javascript:alert(1)",
        },
    )
    assert bad_url.status_code == 400
    assert b"http:// or https://" in bad_url.data

    # Reject spoofed PNG (HTML payload renamed to fake.png)
    fake_png = b"<html><script>alert(1)</script></html>"
    bad_file = client.post(
        "/achievements/add",
        data={
            "title": "Spoofed Image",
            "type": "Certification",
            "certificate_file": (io.BytesIO(fake_png), "fake.png"),
        },
        content_type="multipart/form-data",
    )
    assert bad_file.status_code == 400
    assert b"does not match a valid pdf or image format" in bad_file.data.lower()

    # Reject disallowed extension (.html)
    bad_ext = client.post(
        "/achievements/add",
        data={
            "title": "HTML Upload",
            "type": "Other",
            "certificate_file": (io.BytesIO(b"<html>hi</html>"), "page.html"),
        },
        content_type="multipart/form-data",
    )
    assert bad_ext.status_code == 400
    assert b"only pdf, png, jpg, or webp" in bad_ext.data.lower()
