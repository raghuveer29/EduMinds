"""
EduMinds AI – Semantic Retriever
Replaces TF-IDF with sentence-transformers + FAISS for proper semantic search.

Model  : sentence-transformers/all-MiniLM-L6-v2  (~80 MB, runs fully offline)
Backend: FAISS IndexFlatIP (inner-product / cosine after L2-normalisation)

Drop-in replacement for TFIDFRetriever — same .retrieve(query, top_k) interface.
"""

import os
import numpy as np

# ── Optional dependency guards ────────────────────────────────────────────────
try:
    from sentence_transformers import SentenceTransformer
    ST_AVAILABLE = True
except ImportError:
    ST_AVAILABLE = False
    print("[SemanticRetriever] sentence-transformers not installed. "
          "Run: pip install sentence-transformers")

try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False
    print("[SemanticRetriever] faiss-cpu not installed. "
          "Run: pip install faiss-cpu")

# Model name — small, fast, offline-capable
_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# Shared model instance (loaded once, reused across both domains)
_shared_model = None

def _get_model():
    """Load the SentenceTransformer model once and cache it."""
    global _shared_model
    if _shared_model is None and ST_AVAILABLE:
        print("[SemanticRetriever] Loading all-MiniLM-L6-v2 ...")
        _shared_model = SentenceTransformer(_MODEL_NAME)
        print("[SemanticRetriever] Model ready.")
    return _shared_model


# ── Main class ────────────────────────────────────────────────────────────────
class SemanticRetriever:
    """
    Semantic retriever using sentence-transformers embeddings + FAISS index.

    Each dataset entry is embedded as:
        user_input  +  tags (joined)
    so both semantic meaning and topic keywords are captured.

    Falls back to difflib string matching if dependencies are missing.
    """

    def __init__(self, entries: list):
        self.entries = entries
        self._index = None          # FAISS index
        self._embeddings = None     # numpy array (N, dim)
        self._ready = False

        if ST_AVAILABLE and FAISS_AVAILABLE and entries:
            self._build_index()
        else:
            # Graceful degradation: import TF-IDF fallback at call time
            print("[SemanticRetriever] Falling back to TF-IDF retriever.")

    # ── Index construction ────────────────────────────────────────────────────
    def _build_index(self):
        model = _get_model()
        if model is None:
            return

        # Build text representations: user_input + space + joined tags
        texts = [
            e["user_input"] + " " + " ".join(e.get("tags", []))
            for e in self.entries
        ]

        # Encode all entries in one batch (fast)
        print(f"[SemanticRetriever] Encoding {len(texts)} entries ...")
        embeddings = model.encode(
            texts,
            batch_size=64,
            convert_to_numpy=True,
            show_progress_bar=False,
            normalize_embeddings=True,   # L2-norm → inner product == cosine
        )

        dim = embeddings.shape[1]

        # FAISS inner-product index (cosine similarity after normalisation)
        index = faiss.IndexFlatIP(dim)
        index.add(embeddings.astype(np.float32))

        self._embeddings = embeddings
        self._index = index
        self._ready = True
        print(f"[SemanticRetriever] Index built: {index.ntotal} vectors, dim={dim}.")

    # ── Public API ────────────────────────────────────────────────────────────
    def retrieve(self, query: str, top_k: int = 3) -> list:
        """
        Return top_k most semantically similar dataset entries for query.

        Returns:
            list[dict]  – subset of self.entries, best match first.
                          Returns [] if nothing scores above threshold.
        """
        if not self.entries:
            return []

        # ── Semantic path (preferred) ─────────────────────────────────────
        if self._ready:
            model = _get_model()
            q_emb = model.encode(
                [query],
                convert_to_numpy=True,
                normalize_embeddings=True,
            ).astype(np.float32)

            k = min(top_k, len(self.entries))
            scores, indices = self._index.search(q_emb, k)

            # scores shape: (1, k) — cosine similarity in [-1, 1]
            results = []
            for score, idx in zip(scores[0], indices[0]):
                if idx == -1:
                    continue
                if score < 0.25:          # minimum similarity threshold
                    break
                results.append(self.entries[idx])
            return results

        # ── Fallback: TF-IDF (if dependencies unavailable) ───────────────
        return self._tfidf_fallback(query, top_k)

    # ── TF-IDF fallback (no extra deps) ──────────────────────────────────────
    def _tfidf_fallback(self, query: str, top_k: int) -> list:
        """Minimal keyword-based fallback — same as original TFIDFRetriever."""
        import re, math
        from difflib import SequenceMatcher

        STOPWORDS = {"i","am","is","are","the","a","an","and","or","to","of",
                     "in","my","me","it","do","so","be","can","how","what",
                     "why","not","with","for","on","at","this","that",
                     "have","has","was","were"}

        def tokenize(text):
            text = re.sub(r"[^a-z0-9\s]", " ", text.lower())
            return [w for w in text.split() if w not in STOPWORDS and len(w) > 1]

        docs = [tokenize(e["user_input"] + " " + " ".join(e.get("tags", [])))
                for e in self.entries]
        N = len(docs)
        df = {}
        for doc in docs:
            for t in set(doc):
                df[t] = df.get(t, 0) + 1
        idf = {t: math.log((N+1)/(f+1))+1 for t, f in df.items()}

        def tfidf(tokens):
            freq = {}
            for t in tokens:
                freq[t] = freq.get(t, 0) + 1
            total = len(tokens) or 1
            return {t: (c/total)*idf.get(t, 1.0) for t, c in freq.items()}

        def cosine(a, b):
            shared = set(a) & set(b)
            if not shared:
                return 0.0
            dot = sum(a[t]*b[t] for t in shared)
            ma = math.sqrt(sum(v*v for v in a.values()))
            mb = math.sqrt(sum(v*v for v in b.values()))
            return dot / (ma*mb + 1e-9)

        q_vec = tfidf(tokenize(query))
        scores = []
        for i, doc_tokens in enumerate(docs):
            sim = cosine(q_vec, tfidf(doc_tokens))
            diff = SequenceMatcher(None, query.lower(),
                                   self.entries[i]["user_input"].lower()).ratio()
            scores.append((0.7*sim + 0.3*diff, i))
        scores.sort(reverse=True)
        return [self.entries[i] for s, i in scores[:top_k] if scores[0][0] > 0.05]
