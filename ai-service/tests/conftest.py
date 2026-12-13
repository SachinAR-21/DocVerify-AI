import os
import shutil
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SAMPLES = ROOT.parent / "samples"

# tests run fully offline: Qdrant in memory, hash embeddings, rule-based mock model,
# and a temporary copy of the knowledge base so uploads in tests do not change the real folder
_kb_copy = Path(tempfile.mkdtemp()) / "knowledge_base"
shutil.copytree(ROOT / "knowledge_base", _kb_copy)
os.environ["QDRANT_URL"] = ":memory:"
os.environ["EMBEDDING_PROVIDER"] = "hash"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["KNOWLEDGE_BASE_DIR"] = str(_kb_copy)
os.environ["PROMPTS_DIR"] = str(ROOT / "prompts")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.rag import KnowledgeBase  # noqa: E402


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def kb():
    knowledge_base = KnowledgeBase()
    knowledge_base.ingest_directory()
    return knowledge_base


def sample(name: str) -> bytes:
    return (SAMPLES / name).read_bytes()
