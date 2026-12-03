"""
EduMinds AI – Learning Module: RAG Engine
TF-IDF retrieval over document chunks → grounded LLM answer.
"""
import math
import os
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from ai.learning_module.document_processor import get_chunks, get_latest_material
from ai.ai_service import ai_service

_STOPWORDS = {
    "i","am","is","are","the","a","an","and","or","to","of","in","my","me","it",
    "do","so","be","can","how","what","why","not","with","for","on","at","this",
    "that","have","has","was","were","which","who","where","when","its","by",
    "from","but","as","we","they","our","their","he","she","you","your","will",
    "would","could","should","about","if","then","than","also","into","there",
    "these","those","been","being","had","did","does","get","got","just","now",
    "only","more","some","any","all","up","out","no","s","t",
}

_TUTOR_SYSTEM = (
    "You are a precise AI tutor. Answer ONLY using the provided context from the student's "
    "uploaded study material. Do not invent information not in the context. "
    "If the context is insufficient, say so clearly. Format your answer clearly with "
    "headings if needed. Be thorough but concise."
)

_cache: dict = {}


class _TFIDFRetriever:
    def __init__(self, chunks: list):
        self.chunks = chunks
        self._tok = [self._tokenize(c["content"]) for c in chunks]
        self._idf = self._build_idf()

    def _tokenize(self, text: str) -> list:
        return [w for w in re.sub(r"[^a-z0-9\s]", " ", text.lower()).split()
                if w not in _STOPWORDS and len(w) > 1]

    def _build_idf(self) -> dict:
        N = len(self._tok) or 1
        df: dict = {}
        for toks in self._tok:
            for t in set(toks):
                df[t] = df.get(t, 0) + 1
        return {t: math.log((N + 1) / (f + 1)) + 1 for t, f in df.items()}

    def _vec(self, toks: list) -> dict:
        freq: dict = {}
        for t in toks:
            freq[t] = freq.get(t, 0) + 1
        n = len(toks) or 1
        return {t: (c / n) * self._idf.get(t, 1.0) for t, c in freq.items()}

    @staticmethod
    def _cos(a: dict, b: dict) -> float:
        shared = set(a) & set(b)
        if not shared:
            return 0.0
        dot = sum(a[t] * b[t] for t in shared)
        return dot / (math.sqrt(sum(v*v for v in a.values())) *
                      math.sqrt(sum(v*v for v in b.values())) + 1e-9)

    def retrieve(self, query: str, top_k: int = 5) -> list:
        if not self.chunks:
            return []
        tokens = self._tokenize(query)
        if not tokens:
            return []
        qv = self._vec(tokens)
        scored = sorted([(self._cos(qv, self._vec(t)), i)
                         for i, t in enumerate(self._tok)], reverse=True)
        return [self.chunks[i] for s, i in scored[:top_k] if s > 0.01]


def _get_retriever(session_id: str) -> _TFIDFRetriever:
    if session_id not in _cache:
        _cache[session_id] = _TFIDFRetriever(get_chunks(session_id))
    return _cache[session_id]


def invalidate(session_id: str):
    _cache.pop(session_id, None)


def answer_question(session_id: str, question: str, top_k: int = 5) -> dict:
    """RAG: retrieve top chunks → grounded LLM answer."""
    q_clean = question.strip()
    if not q_clean:
        return {"success": False, "error": "Question is empty."}

    retriever = _get_retriever(session_id)
    all_chunks = retriever.chunks

    if not all_chunks:
        # Try reloading chunks from DB (in case material was indexed just now)
        invalidate(session_id)
        retriever = _get_retriever(session_id)
        all_chunks = retriever.chunks

    # CASE 1: Truly NO indexed material exists for this session
    if not all_chunks:
        return {
            "success": False,
            "error": "No study material indexed for this session. Please upload a document first.",
            "answer": None,
            "sources": [],
        }

    # Conversational greeting check (e.g. "hi", "hello", "hey")
    # Acknowledge material readiness without fabricating document content
    greeting_pattern = r"^(hi|hello|hey|greetings|good morning|good afternoon|good evening)\b[!?.]*$"
    if re.match(greeting_pattern, q_clean.lower()):
        return {
            "success": True,
            "question": question,
            "answer": "Hello! I am your AI Tutor. Your study material is indexed and ready. Ask me any question, or request a summary, key concepts, or practice questions based on your document.",
            "sources": [],
            "chunks_used": 0,
        }

    # Similarity-based retrieval
    chunks = retriever.retrieve(q_clean, top_k=top_k)

    # CASE 2: Material exists, but retrieval had 0 / low keyword matches
    # (e.g. "Summarize this material", high-level synthesis, or stopword-only queries)
    # Fallback to the most representative initial/broad chunks of the indexed material
    if not chunks:
        chunks = all_chunks[:min(top_k, len(all_chunks))]

    context = "\n\n---\n\n".join(
        f"[Chunk {c['chunk_index']+1}]\n{c['content']}" for c in chunks
    )
    prompt = (f"CONTEXT FROM STUDENT'S STUDY MATERIAL:\n{context}\n\n"
              f"STUDENT'S QUESTION:\n{question}\n\n"
              "Answer based ONLY on the context above. Be clear and helpful.")

    answer = ai_service.generate(prompt, system=_TUTOR_SYSTEM, max_tokens=1500, temperature=0.3)

    if not answer:
        # Graceful fallback: surface best chunk excerpts
        answer = ("Based on your uploaded material, here are the most relevant excerpts:\n\n"
                  + "\n\n---\n\n".join(f"{c['content']}" for c in chunks))

    return {
        "success": True,
        "question": question,
        "answer": answer,
        "sources": [{"chunk_index": c["chunk_index"],
                     "excerpt": c["content"][:200] + "..."
                     if len(c["content"]) > 200 else c["content"]} for c in chunks],
        "chunks_used": len(chunks),
    }
