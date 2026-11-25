import os

os.environ["DATABASE_URL"] = "sqlite:////tmp/paperstack-test-placeholder.db"
os.environ["ADMIN_USERNAME"] = "library-admin"
os.environ["ADMIN_PASSWORD"] = "test-password"
os.environ["SECRET_KEY"] = "test-only-signing-key"
os.environ["UPLOAD_DIR"] = "/tmp/paperstack-test-placeholder-uploads"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main


ORIGIN = {"Origin": "http://testserver"}


def make_client(tmp_path, monkeypatch):
    database = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    monkeypatch.setattr(main, "engine", database)
    monkeypatch.setattr(main, "SessionLocal", sessionmaker(bind=database, expire_on_commit=False))
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)
    return TestClient(main.app)


def test_admin_can_upload_download_and_delete_pdf(tmp_path, monkeypatch):
    with make_client(tmp_path, monkeypatch) as client:
        rejected = client.post(
            "/api/documents",
            headers=ORIGIN,
            files={"file": ("guide.pdf", b"%PDF-1.7 fake", "application/pdf")},
        )
        assert rejected.status_code == 401
        rejected_rename = client.patch(
            "/api/documents/1",
            headers=ORIGIN,
            json={"name": "renamed"},
        )
        assert rejected_rename.status_code == 401
        rejected_order = client.put(
            "/api/documents/order",
            headers=ORIGIN,
            json={"document_ids": []},
        )
        assert rejected_order.status_code == 401

        invalid_login = client.post(
            "/api/auth/login",
            headers=ORIGIN,
            json={"username": "library-admin", "password": "wrong"},
        )
        assert invalid_login.status_code == 401
        login = client.post(
            "/api/auth/login",
            headers=ORIGIN,
            json={"username": "library-admin", "password": "test-password"},
        )
        assert login.status_code == 200

        invalid_pdf = client.post(
            "/api/documents",
            headers=ORIGIN,
            files={"file": ("not-a-pdf.pdf", b"not a PDF", "application/pdf")},
        )
        assert invalid_pdf.status_code == 400

        uploaded = client.post(
            "/api/documents",
            headers=ORIGIN,
            files={"file": ("../guide.pdf", b"%PDF-1.7 sample", "application/pdf")},
        )
        assert uploaded.status_code == 201
        document = uploaded.json()
        assert document["filename"] == "guide.pdf"

        renamed = client.patch(
            f"/api/documents/{document['id']}",
            headers=ORIGIN,
            json={"name": "Calculus notes"},
        )
        assert renamed.status_code == 200
        assert renamed.json()["filename"] == "Calculus notes.pdf"

        listed = client.get("/api/documents")
        assert [item["id"] for item in listed.json()] == [document["id"]]
        assert listed.json()[0]["filename"] == "Calculus notes.pdf"
        downloaded = client.get(f"/api/documents/{document['id']}/download")
        assert downloaded.status_code == 200
        assert downloaded.content == b"%PDF-1.7 sample"
        assert downloaded.headers["content-type"] == "application/pdf"

        deleted = client.delete(f"/api/documents/{document['id']}", headers=ORIGIN)
        assert deleted.status_code == 204
        assert client.get("/api/documents").json() == []
        assert client.get(f"/api/documents/{document['id']}/download").status_code == 404


def test_admin_can_reorder_documents(tmp_path, monkeypatch):
    with make_client(tmp_path, monkeypatch) as client:
        login = client.post(
            "/api/auth/login",
            headers=ORIGIN,
            json={"username": "library-admin", "password": "test-password"},
        )
        assert login.status_code == 200

        first = client.post(
            "/api/documents",
            headers=ORIGIN,
            files={"file": ("first.pdf", b"%PDF-1.7 first", "application/pdf")},
        ).json()
        second = client.post(
            "/api/documents",
            headers=ORIGIN,
            files={"file": ("second.pdf", b"%PDF-1.7 second", "application/pdf")},
        ).json()

        reordered = client.put(
            "/api/documents/order",
            headers=ORIGIN,
            json={"document_ids": [second["id"], first["id"]]},
        )
        assert reordered.status_code == 200
        assert [item["id"] for item in client.get("/api/documents").json()] == [
            second["id"],
            first["id"],
        ]

        incomplete = client.put(
            "/api/documents/order",
            headers=ORIGIN,
            json={"document_ids": [first["id"], first["id"]]},
        )
        assert incomplete.status_code == 400


def test_mutations_require_same_origin(tmp_path, monkeypatch):
    with make_client(tmp_path, monkeypatch) as client:
        response = client.post(
            "/api/auth/login",
            json={"username": "library-admin", "password": "test-password"},
        )
        assert response.status_code == 403
        rename_response = client.patch("/api/documents/1", json={"name": "renamed"})
        assert rename_response.status_code == 403
        order_response = client.put("/api/documents/order", json={"document_ids": []})
        assert order_response.status_code == 403


def test_startup_migrates_existing_documents_table(tmp_path, monkeypatch):
    database = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with database.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE documents (id INTEGER PRIMARY KEY, filename VARCHAR(255) NOT NULL, "
            "storage_name VARCHAR(36) NOT NULL UNIQUE, uploaded_at DATETIME)"
        )
    monkeypatch.setattr(main, "engine", database)
    monkeypatch.setattr(main, "SessionLocal", sessionmaker(bind=database, expire_on_commit=False))
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path)

    with TestClient(main.app):
        column_names = {column["name"] for column in inspect(database).get_columns("documents")}
        assert "sort_order" in column_names
