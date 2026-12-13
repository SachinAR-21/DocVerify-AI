"""DocVerify AI service: text extraction, LLM, RAG knowledge base and the verification pipeline."""

import json
import logging
import re
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import ValidationError

from app.config import get_settings
from app.extraction import extract_text
from app.llm import LLMError, get_provider
from app.pipeline import verify_application
from app.prompts import list_prompts, load_template
from app.rag import KB_EXTENSIONS, KnowledgeBase
from app.schemas import ApplicationReport, VerifyPayload

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ai-service")

state: dict = {"kb": None, "kb_error": None}
kb_lock = threading.Lock()


def load_knowledge_base() -> bool:
    try:
        kb = KnowledgeBase()
        if get_settings().reindex_on_start or kb.count() == 0:
            kb.ingest_directory()
        state["kb"], state["kb_error"] = kb, None
        return True
    except Exception as exc:  # e.g. Qdrant is not reachable yet
        log.warning("knowledge base could not be loaded: %s", exc)
        state["kb_error"] = str(exc)
        return False


def get_kb() -> KnowledgeBase:
    # if Qdrant was not ready at startup, try again now
    if state["kb"] is None and not load_knowledge_base():
        raise HTTPException(503, f"Knowledge base not ready: {state['kb_error']}")
    return state["kb"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    for _ in range(15):  # wait up to ~30 seconds for Qdrant
        if load_knowledge_base():
            break
        time.sleep(2)
    yield


app = FastAPI(title="DocVerify AI service", version="0.3.0", lifespan=lifespan)


@app.get("/health")
def health():
    settings = get_settings()
    try:
        llm = get_provider()
        llm_info = {"provider": llm.name, "model": llm.model}
    except LLMError as exc:
        llm_info = {"provider": "error", "model": str(exc)}
    kb = state["kb"]
    return {
        "status": "ok" if kb else "degraded",
        "llm": llm_info,
        "embedding_model": kb.embedder.name if kb else None,
        "vector_db": settings.qdrant_url,
        "knowledge_base_chunks": kb.count() if kb else 0,
        "error": state["kb_error"],
    }


@app.post("/verify-application", response_model=ApplicationReport)
async def verify(payload: str = Form(...), files: list[UploadFile] = File(...)):
    """Checks all documents of one application. payload is JSON (see VerifyPayload), files in the same order."""
    try:
        data = VerifyPayload.model_validate(json.loads(payload))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(422, f"invalid payload: {exc}") from exc
    if len(files) != len(data.documents):
        raise HTTPException(422, "number of files and documents does not match")
    contents = [await f.read() for f in files]
    try:
        llm = get_provider()
    except LLMError as exc:
        raise HTTPException(503, str(exc)) from exc
    return verify_application(llm, get_kb(), data, contents)


@app.post("/extract")
async def extract(file: UploadFile = File(...)):
    text, method = extract_text(file.filename or "file", await file.read())
    return {"method": method, "characters": len(text), "text": text}


@app.get("/search")
def search(q: str, top_k: int = 4):
    return get_kb().search(q, top_k)


# ---------------------------------------------------------------- knowledge base management
@app.get("/knowledge-base")
def knowledge_base():
    return get_kb().list_documents()


@app.post("/knowledge-base")
async def upload_kb_document(file: UploadFile = File(...)):
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in KB_EXTENSIONS:
        raise HTTPException(400, "Only .md, .txt and .pdf files can be added to the knowledge base")
    data = await file.read()
    text, _ = extract_text(name, data)
    if not text:
        raise HTTPException(400, "No text found in the file")
    folder = Path(get_settings().knowledge_base_dir)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    with kb_lock:
        chunks = get_kb().add_document(name, text)
    return {"source": name, "chunks": chunks}


@app.post("/knowledge-base/reindex")
def reindex():
    with kb_lock:
        return get_kb().ingest_directory()


# ---------------------------------------------------------------- prompts
@app.get("/prompts")
def prompts():
    return list_prompts()


@app.get("/prompts/{name}/{version}")
def prompt(name: str, version: str):
    if not re.fullmatch(r"[a-z_]+", name) or not re.fullmatch(r"v\d+", version):
        raise HTTPException(404, "Prompt not found")
    try:
        template = load_template(name, version)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Prompt not found") from exc
    return {
        "name": name,
        "version": version,
        "description": template.description,
        "system": template.system,
        "user": template.user,
    }
