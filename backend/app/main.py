import hmac
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy import DateTime, Integer, String, create_engine, func, inspect, select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from starlette.middleware.sessions import SessionMiddleware

MAX_FILE_SIZE = 20 * 1024 * 1024
DATABASE_URL = os.environ.get("DATABASE_URL")
DB_HOST = os.environ.get("DB_HOST")
POSTGRES_DB = os.environ.get("POSTGRES_DB")
POSTGRES_USER = os.environ.get("POSTGRES_USER")
POSTGRES_PASSWORD = os.environ.get("POSTGRES_PASSWORD")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")
SECRET_KEY = os.environ.get("SECRET_KEY")
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", "/data/uploads"))

if DB_HOST:
    DATABASE_URL = URL.create(
        "postgresql+psycopg",
        username=POSTGRES_USER,
        password=POSTGRES_PASSWORD,
        host=DB_HOST,
        database=POSTGRES_DB,
        port=5432,
    )

missing = [
    name
    for name, value in (
        ("DATABASE_URL", DATABASE_URL),
        ("ADMIN_USERNAME", ADMIN_USERNAME),
        ("ADMIN_PASSWORD", ADMIN_PASSWORD),
        ("SECRET_KEY", SECRET_KEY),
    )
    if not value
]
if missing:
    raise RuntimeError(f"Required environment variables are missing: {', '.join(missing)}")


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_name: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))


engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@asynccontextmanager
async def lifespan(_: FastAPI):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        columns = {column["name"] for column in inspect(connection).get_columns("documents")}
        if "sort_order" not in columns:
            connection.execute(
                text("ALTER TABLE documents ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0")
            )
    yield


def get_db():
    with SessionLocal() as db:
        yield db


def require_admin(request: Request) -> None:
    if request.session.get("admin") is not True:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin sign-in required")


def validate_pdf_name(filename: str | None) -> str:
    safe_name = Path((filename or "").replace("\\", "/")).name.strip()
    if not safe_name or len(safe_name) > 255 or Path(safe_name).suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail="Choose a PDF file with a .pdf filename")
    return safe_name


def validate_pdf_display_name(name: str) -> str:
    safe_name = Path(name.replace("\\", "/")).name.strip()
    if safe_name.lower().endswith(".pdf"):
        safe_name = safe_name[:-4].strip()
    if not safe_name or len(safe_name) > 251:
        raise HTTPException(status_code=400, detail="Enter a valid PDF name")
    return f"{safe_name}.pdf"


def is_pdf(content: bytes) -> bool:
    return content.startswith(b"%PDF-")


def safe_file_path(storage_name: str) -> Path:
    if not re.fullmatch(r"[0-9a-f-]{36}", storage_name):
        raise HTTPException(status_code=404, detail="Document not found")
    return UPLOAD_DIR / storage_name


class LoginRequest(BaseModel):
    username: str
    password: str


class RenameRequest(BaseModel):
    name: str


class DocumentOrderRequest(BaseModel):
    document_ids: list[int]


app = FastAPI(title="ENSICAEN PDF Library API", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    session_cookie="paperstack_admin",
    max_age=60 * 60 * 12,
    same_site="strict",
    https_only=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
)


@app.middleware("http")
async def check_mutation_origin(request: Request, call_next):
    is_mutation = request.method in {"POST", "PATCH", "PUT", "DELETE"} and request.url.path.startswith("/api/")
    if is_mutation:
        origin = request.headers.get("origin")
        if not origin or urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse(status_code=403, content={"detail": "Invalid request origin"})
    return await call_next(request)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/auth/me")
def current_admin(request: Request):
    return {"authenticated": request.session.get("admin") is True}


@app.post("/api/auth/login")
def login(credentials: LoginRequest, request: Request):
    username_ok = hmac.compare_digest(credentials.username.encode(), ADMIN_USERNAME.encode())
    password_ok = hmac.compare_digest(credentials.password.encode(), ADMIN_PASSWORD.encode())
    if not (username_ok and password_ok):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    request.session.clear()
    request.session["admin"] = True
    return {"authenticated": True}


@app.post("/api/auth/logout")
def logout(request: Request):
    request.session.clear()
    return {"authenticated": False}


@app.get("/api/documents")
def list_documents(db: Session = Depends(get_db)):
    documents = db.scalars(
        select(Document).order_by(
            Document.sort_order.asc(),
            Document.uploaded_at.desc(),
            Document.id.desc(),
        )
    ).all()
    return [
        {"id": doc.id, "filename": doc.filename, "uploaded_at": doc.uploaded_at}
        for doc in documents
    ]


@app.get("/api/documents/{document_id}/download")
def download_document(document_id: int, db: Session = Depends(get_db)):
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    path = safe_file_path(document.storage_name)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Document file is missing")
    return FileResponse(path, media_type="application/pdf", filename=document.filename)


@app.post("/api/documents", status_code=201, dependencies=[Depends(require_admin)])
async def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db)):
    destination: Path | None = None
    try:
        filename = validate_pdf_name(file.filename)
        content = await file.read(MAX_FILE_SIZE + 1)
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(status_code=413, detail="PDF must be 20 MiB or smaller")
        if not is_pdf(content):
            raise HTTPException(status_code=400, detail="The selected file is not a valid PDF")

        storage_name = str(uuid4())
        destination = UPLOAD_DIR / storage_name
        destination.write_bytes(content)
        next_order = (db.scalar(select(func.max(Document.sort_order))) or -1) + 1
        document = Document(filename=filename, storage_name=storage_name, sort_order=next_order)
        db.add(document)
        db.commit()
        db.refresh(document)
    except Exception:
        if destination is not None:
            destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    return {"id": document.id, "filename": document.filename, "uploaded_at": document.uploaded_at}


@app.put("/api/documents/order", dependencies=[Depends(require_admin)])
def reorder_documents(order: DocumentOrderRequest, db: Session = Depends(get_db)):
    existing_ids = db.scalars(select(Document.id)).all()
    if len(order.document_ids) != len(existing_ids) or set(order.document_ids) != set(existing_ids):
        raise HTTPException(status_code=400, detail="Order must include each document exactly once")

    documents = {
        document.id: document
        for document in db.scalars(select(Document).where(Document.id.in_(existing_ids))).all()
    }
    for position, document_id in enumerate(order.document_ids):
        documents[document_id].sort_order = position
    db.commit()
    return {"document_ids": order.document_ids}


@app.patch("/api/documents/{document_id}", dependencies=[Depends(require_admin)])
def rename_document(document_id: int, rename: RenameRequest, db: Session = Depends(get_db)):
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    document.filename = validate_pdf_display_name(rename.name)
    db.commit()
    return {"id": document.id, "filename": document.filename}


@app.delete("/api/documents/{document_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_document(document_id: int, db: Session = Depends(get_db)):
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    path = safe_file_path(document.storage_name)
    try:
        path.unlink(missing_ok=True)
        db.delete(document)
        db.commit()
    except Exception:
        db.rollback()
        raise
