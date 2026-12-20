"""RAG knowledge base: split documents into chunks, embed them, store them in Qdrant and search them."""

import hashlib
import logging
import math
import re
import uuid
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from app.config import get_settings
from app.extraction import extract_text

log = logging.getLogger(__name__)

KB_EXTENSIONS = {".md", ".txt", ".pdf"}


# ---------------------------------------------------------------- chunking
def chunk_text(text: str, source: str, size: int, overlap: int) -> list[dict]:
    """Splits a document by its headings first, then long sections by paragraphs.
    Every chunk keeps the heading so it still makes sense on its own."""
    sections, title, current = [], "", []
    for line in text.splitlines():
        if re.match(r"^#{1,3} ", line):
            if current:
                sections.append((title, "\n".join(current).strip()))
            title, current = line.lstrip("#").strip(), []
        else:
            current.append(line)
    if current:
        sections.append((title, "\n".join(current).strip()))

    chunks = []
    for section, body in sections:
        if not body:
            continue
        paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
        piece = ""
        for paragraph in paragraphs:
            if piece and len(piece) + len(paragraph) > size:
                chunks.append((section, piece))
                piece = piece[-overlap:] + "\n" + paragraph  # small overlap keeps the context
            else:
                piece = f"{piece}\n\n{paragraph}" if piece else paragraph
        if piece:
            chunks.append((section, piece))

    return [
        {"source": source, "section": section, "text": f"{section}\n{body}".strip(), "index": i}
        for i, (section, body) in enumerate(chunks)
    ]


def chunk_fixed(text: str, source: str, size: int, overlap: int) -> list[dict]:
    """Simple alternative: windows of `size` characters, ignoring the document structure.
    Only used to compare chunking strategies in the evaluation (Phase 4)."""
    text = " ".join(text.split())
    chunks, start = [], 0
    while start < len(text):
        chunks.append(text[start : start + size])
        start += max(1, size - overlap)
    return [{"source": source, "section": f"part {i + 1}", "text": c, "index": i} for i, c in enumerate(chunks)]


# ---------------------------------------------------------------- embeddings
class HashEmbedder:
    """Very simple embedding without a model (feature hashing of words and word pairs).
    Used in the tests and as a fallback when the embedding model can not be downloaded."""

    name = "hash-384"
    dim = 384

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            words = re.findall(r"[a-z0-9.]+", text.lower())
            vector = [0.0] * self.dim
            for token in words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]:
                digest = hashlib.md5(token.encode()).digest()
                index = int.from_bytes(digest[:4], "little") % self.dim
                vector[index] += 1.0 if digest[4] % 2 else -1.0
            norm = math.sqrt(sum(x * x for x in vector)) or 1.0
            vectors.append([x / norm for x in vector])
        return vectors


class FastEmbedder:
    """Real sentence embeddings (BAAI/bge-small-en-v1.5, 384 dimensions) running locally with ONNX."""

    dim = 384

    def __init__(self, model_name: str, cache_dir: str):
        from fastembed import TextEmbedding

        self.name = model_name
        self.model = TextEmbedding(model_name, cache_dir=cache_dir)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self.model.embed(texts)]


def create_embedder():
    settings = get_settings()
    if settings.embedding_provider == "fastembed":
        try:
            return FastEmbedder(settings.embedding_model, settings.embedding_cache_dir)
        except Exception as exc:
            log.warning("could not load %s (%s), falling back to hash embeddings", settings.embedding_model, exc)
    return HashEmbedder()


# ---------------------------------------------------------------- knowledge base
class KnowledgeBase:
    def __init__(self, client: QdrantClient | None = None, embedder=None):
        settings = get_settings()
        self.settings = settings
        if client is None:
            url = settings.qdrant_url
            client = QdrantClient(location=":memory:") if url == ":memory:" else QdrantClient(url=url, timeout=10)
        self.client = client
        self.embedder = embedder or create_embedder()
        self.collection = settings.collection_name

    def ensure_collection(self) -> None:
        if self.client.collection_exists(self.collection):
            info = self.client.get_collection(self.collection)
            if info.config.params.vectors.size == self.embedder.dim:
                return
            self.client.delete_collection(self.collection)
        self.client.create_collection(
            self.collection, vectors_config=VectorParams(size=self.embedder.dim, distance=Distance.COSINE)
        )

    def count(self) -> int:
        if not self.client.collection_exists(self.collection):
            return 0
        return self.client.count(self.collection).count

    def add_document(self, source: str, text: str) -> int:
        """Adds (or replaces) one knowledge-base document. Returns the number of chunks."""
        self.ensure_collection()
        self.delete_document(source)
        chunker = chunk_fixed if self.settings.chunking == "fixed" else chunk_text
        chunks = chunker(text, source, self.settings.chunk_size, self.settings.chunk_overlap)
        if not chunks:
            return 0
        vectors = self.embedder.embed([c["text"] for c in chunks])
        points = [
            PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source}#{c['index']}")), vector=v, payload=c)
            for c, v in zip(chunks, vectors, strict=True)
        ]
        self.client.upsert(self.collection, points=points)
        return len(points)

    def delete_document(self, source: str) -> None:
        from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

        if self.client.collection_exists(self.collection):
            self.client.delete(
                self.collection,
                points_selector=FilterSelector(
                    filter=Filter(must=[FieldCondition(key="source", match=MatchValue(value=source))])
                ),
            )

    def ingest_directory(self, directory: str | None = None) -> dict[str, int]:
        """(Re)builds the whole knowledge base from the files in the folder."""
        folder = Path(directory or self.settings.knowledge_base_dir)
        if self.client.collection_exists(self.collection):
            self.client.delete_collection(self.collection)
        self.ensure_collection()
        result = {}
        for file in sorted(folder.iterdir()):
            if file.suffix.lower() in KB_EXTENSIONS:
                text, _ = extract_text(file.name, file.read_bytes())
                result[file.name] = self.add_document(file.name, text)
        log.info("knowledge base indexed: %s", result)
        return result

    def list_documents(self) -> list[dict]:
        if not self.client.collection_exists(self.collection):
            return []
        counts: dict[str, int] = {}
        offset = None
        while True:
            points, offset = self.client.scroll(self.collection, limit=256, offset=offset, with_payload=["source"])
            for point in points:
                counts[point.payload["source"]] = counts.get(point.payload["source"], 0) + 1
            if offset is None:
                break
        return [{"source": source, "chunks": n} for source, n in sorted(counts.items())]

    def search(self, query: str, top_k: int | None = None) -> list[dict]:
        if self.count() == 0:
            return []
        vector = self.embedder.embed([query])[0]
        hits = self.client.query_points(self.collection, query=vector, limit=top_k or self.settings.top_k).points
        return [
            {
                "id": f"S{i + 1}",
                "source": hit.payload["source"],
                "section": hit.payload["section"],
                "text": hit.payload["text"],
                "score": round(hit.score, 3),
            }
            for i, hit in enumerate(hits)
        ]
