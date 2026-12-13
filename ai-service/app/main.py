"""DocVerify AI service: text extraction, LLM, RAG knowledge base and the verification pipeline."""

import logging
import re

from fastapi import FastAPI, File, HTTPException, UploadFile

from app.extraction import extract_text
from app.llm import LLMError, get_provider
from app.prompts import list_prompts, load_template

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ai-service")

app = FastAPI(title="DocVerify AI service", version="0.3.0")


@app.get("/health")
def health():
    try:
        llm = get_provider()
        llm_info = {"provider": llm.name, "model": llm.model}
    except LLMError as exc:
        llm_info = {"provider": "error", "model": str(exc)}
    return {"status": "ok", "llm": llm_info}


@app.post("/extract")
async def extract(file: UploadFile = File(...)):
    text, method = extract_text(file.filename or "file", await file.read())
    return {"method": method, "characters": len(text), "text": text}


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
