import json
import re
import random
import math
from difflib import SequenceMatcher
import config

DATASET_PATH = config.DATASET_PATH

try:
    from ai.semantic_retriever import SemanticRetriever
    SEMANTIC_AVAILABLE = True
except ImportError:
    SEMANTIC_AVAILABLE = False

class DatasetLoader:
    def __init__(self):
        self.mental_health = []
        self.academic = []
        self._load()

    def _load(self):
        try:
            with open(DATASET_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.mental_health = data.get("mental_health_conversations", [])
                self.academic = data.get("academic_advising", [])
        except Exception as e:
            print(f"[DatasetLoader] Error loading dataset.json: {e}")

class TFIDFRetriever:
    def __init__(self, data_list):
        self.data = data_list
        self.vocab = {}
        self.doc_vectors = []
        self._build_index()

    def _tokenize(self, text):
        text = str(text).lower()
        words = re.findall(r'\b[a-z0-9]+\b', text)
        return [w for w in words if w not in {"the","is","in","and","to","a","of","for","it","with"}]

    def _compute_tf(self, tokens):
        tf = {}
        total = len(tokens)
        if total == 0: return tf
        for t in tokens:
            tf[t] = tf.get(t, 0) + 1
        for t in tf:
            tf[t] = tf[t] / total
        return tf

    def _build_index(self):
        if not self.data: return
        doc_tokens = []
        df = {}
        for entry in self.data:
            q = entry.get("user_query", "") + " " + entry.get("context", "")
            tokens = self._tokenize(q)
            doc_tokens.append(tokens)
            unique = set(tokens)
            for t in unique:
                df[t] = df.get(t, 0) + 1

        N = len(self.data)
        idf = {}
        for t, count in df.items():
            idf[t] = math.log(N / (1 + count))
        self.vocab = idf

        for tokens in doc_tokens:
            tf = self._compute_tf(tokens)
            vec = {}
            for t, val in tf.items():
                if t in self.vocab:
                    vec[t] = val * self.vocab[t]
            self.doc_vectors.append(vec)

    def retrieve(self, query, top_k=3):
        if not self.data: return []
        tokens = self._tokenize(query)
        q_tf = self._compute_tf(tokens)
        q_vec = {}
        for t, val in q_tf.items():
            if t in self.vocab:
                q_vec[t] = val * self.vocab[t]

        q_norm = math.sqrt(sum(v*v for v in q_vec.values()))
        if q_norm == 0:
            return []

        scores = []
        for i, d_vec in enumerate(self.doc_vectors):
            d_norm = math.sqrt(sum(v*v for v in d_vec.values()))
            if d_norm == 0:
                scores.append((0, i))
                continue
            dot = sum(q_vec.get(t, 0) * d_vec.get(t, 0) for t in q_vec)
            scores.append((dot / (q_norm * d_norm), i))

        scores.sort(reverse=True, key=lambda x: x[0])
        results = []
        for score, idx in scores[:top_k]:
            if score > 0.05:
                results.append(self.data[idx])
        return results

_loader = DatasetLoader()
_counselor_retriever = None
_mentor_retriever = None

def _get_retriever(domain):
    global _counselor_retriever, _mentor_retriever
    if SEMANTIC_AVAILABLE:
        if domain == "counselor":
            if not _counselor_retriever:
                _counselor_retriever = SemanticRetriever(entries=_loader.mental_health)
            return _counselor_retriever
        else:
            if not _mentor_retriever:
                _mentor_retriever = SemanticRetriever(entries=_loader.academic)
            return _mentor_retriever
    else:
        if domain == "counselor":
            if not _counselor_retriever:
                _counselor_retriever = TFIDFRetriever(_loader.mental_health)
            return _counselor_retriever
        else:
            if not _mentor_retriever:
                _mentor_retriever = TFIDFRetriever(_loader.academic)
            return _mentor_retriever

def rag_retrieve_multi(query, domain="counselor", top_k=3):
    retriever = _get_retriever(domain)
    results = retriever.retrieve(query, top_k=top_k)
    if not results:
        return None

    if len(results) == 1:
        return results[0]["response"]

    seen = set()
    sentences = []
    for entry in results:
        resp = entry.get("response", "").strip()
        for sent in re.split(r'(?<=[.!?])\s+', resp):
            sent = sent.strip()
            key = sent.lower()
            if sent and key not in seen and len(sent) > 20:
                seen.add(key)
                sentences.append(sent)

    if not sentences:
        return results[0]["response"]

    return " ".join(sentences[:3])

def _smart_mentor(query):
    ans = rag_retrieve_multi(query, domain="mentor", top_k=1)
    if ans: return ans
    return "That's an interesting question. While I don't have a specific guide for that right now, breaking the problem down into smaller steps usually helps!"
