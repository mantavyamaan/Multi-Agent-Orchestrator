"""Vector database integration for Semantic Memory."""
import hashlib
import os
from datetime import datetime, timezone

import chromadb

_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "chroma_db")

class SemanticMemory:
    def __init__(self, collection_name: str = "agent_memory"):
        self.client = chromadb.PersistentClient(path=_DB_PATH)
        self.collection = self.client.get_or_create_collection(name=collection_name)

    def save(self, text: str) -> str:
        """Save a memory and return its ID. The ID comes from the text, so saving the same fact
        again (a retry does that) replaces it instead of filling the results with copies."""
        memory_id = hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:16]
        saved_at = datetime.now(timezone.utc).date().isoformat()
        self.collection.upsert(ids=[memory_id], documents=[text], metadatas=[{"saved_at": saved_at}])
        return memory_id

    def search(self, query: str, n_results: int = 3) -> list[dict]:
        """The memories closest in meaning, best first.

        There is always a closest one, however unrelated, so each comes with its similarity.
        Chroma's default model returns vectors of length 1 and measures their squared distance
        d, which makes the cosine similarity 1 - d / 2.
        """
        found = self.collection.query(query_texts=[query], n_results=n_results)
        if not found["documents"] or not found["documents"][0]:
            return []
        metadatas = found["metadatas"][0]
        return [
            {"text": text, "similarity": 1 - distance / 2, "saved_at": (metadata or {}).get("saved_at", "earlier")}
            for text, distance, metadata in zip(found["documents"][0], found["distances"][0], metadatas)
        ]

semantic_memory = SemanticMemory()
