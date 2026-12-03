import os
import re

_emotion_classifier = None
_classifier_initialized = False
HF_AVAILABLE = True


def _find_cached_snapshot():
    """Locates the snapshot directory in the local HuggingFace cache if present."""
    try:
        cache_dir = os.path.expanduser(
            "~/.cache/huggingface/hub/models--j-hartmann--emotion-english-distilroberta-base/snapshots"
        )
        if os.path.isdir(cache_dir):
            for entry in os.listdir(cache_dir):
                full_path = os.path.join(cache_dir, entry)
                if os.path.isdir(full_path) and os.path.isfile(os.path.join(full_path, "config.json")):
                    return full_path
    except Exception:
        pass
    return None


def _get_emotion_classifier():
    """
    Lazily loads the HuggingFace emotion classifier pipeline once (singleton).
    Prefers locally cached files to avoid startup/runtime network blocking.
    Falls back gracefully to None if transformers or model files are unavailable.
    """
    global _emotion_classifier, _classifier_initialized, HF_AVAILABLE
    if _classifier_initialized:
        return _emotion_classifier

    _classifier_initialized = True
    try:
        from transformers import pipeline

        # 1. Prefer local cached snapshot directory directly (fastest, offline-first)
        cached_snapshot = _find_cached_snapshot()
        if cached_snapshot:
            try:
                _emotion_classifier = pipeline(
                    "text-classification",
                    model=cached_snapshot,
                    top_k=1
                )
                HF_AVAILABLE = True
                return _emotion_classifier
            except Exception as snap_err:
                print(f"[HF Emotion Init] Snapshot load failed: {snap_err}")

        # 2. Try loading with local_files_only=True
        try:
            _emotion_classifier = pipeline(
                "text-classification",
                model="j-hartmann/emotion-english-distilroberta-base",
                top_k=1,
                local_files_only=True
            )
            HF_AVAILABLE = True
            return _emotion_classifier
        except Exception as local_err:
            # 3. If local cache lookup fails, try regular initialization
            try:
                _emotion_classifier = pipeline(
                    "text-classification",
                    model="j-hartmann/emotion-english-distilroberta-base",
                    top_k=1
                )
                HF_AVAILABLE = True
                return _emotion_classifier
            except Exception as net_err:
                print(f"[HF Emotion Init Error] Model unavailable: {net_err}")
                _emotion_classifier = None
                HF_AVAILABLE = False
                return None
    except ImportError:
        HF_AVAILABLE = False
        _emotion_classifier = None
        return None
    except Exception as e:
        print(f"[HF Emotion Init Error] {e}")
        HF_AVAILABLE = False
        _emotion_classifier = None
        return None


def get_emotion_from_text(text: str) -> str:
    """Uses HuggingFace (DistilRoBERTa) to detect emotion in text. Falls back to keyword matching."""
    if not text.strip():
        return "neutral"

    # Define helper variables and functions
    tl = text.lower()
    
    def is_negated(text: str, keyword: str) -> bool:
        kw_esc = re.escape(keyword)
        prefix_pattern = r"\b(not|don'?t|dont|never|no|without|stop|less|no\s+longer|no\s+more)\b\s+(?:[a-zA-Z']+\s+){0,2}" + kw_esc
        if re.search(prefix_pattern, text):
            return True
        suffix_pattern = kw_esc + r"\s+(?:[a-zA-Z']+\s+){0,2}\b(anymore|gone|resolved|cleared|over|away)\b"
        if re.search(suffix_pattern, text):
            return True
        return False

    core_feelings = ["anxious", "anxiety", "stressed", "stress", "worried", "worry", "sad", "depressed", "overwhelmed", "angry", "frustrated", "lonely", "good", "happy"]
    has_negated_feeling = any(f in tl and is_negated(tl, f) for f in core_feelings)

    classifier = _get_emotion_classifier()
    if classifier:
        try:
            results = classifier(text)
            if results and isinstance(results, list) and len(results) > 0:
                label = results[0][0]["label"]
                # HuggingFace mapping: fear, sadness, anger, joy, surprise, disgust, neutral
                # If HuggingFace returns a negative emotion but that category's keyword is negated in the text,
                # override it to neutral (provided no other active feeling keywords exist).
                active_fear = any(kw in tl and not is_negated(tl, kw) for kw in ["anxious", "anxiety", "worry", "worried", "panic", "scared", "fear", "afraid", "stress", "stressed", "overwhelmed"])
                active_sadness = any(kw in tl and not is_negated(tl, kw) for kw in ["sad", "depressed", "cry", "miserable", "lonely", "hopeless"])
                active_anger = any(kw in tl and not is_negated(tl, kw) for kw in ["angry", "mad", "rage", "frustrated"])
                active_joy = any(kw in tl and not is_negated(tl, kw) for kw in ["happy", "joy", "glad", "good"])

                if label == "fear" and any(kw in tl and is_negated(tl, kw) for kw in ["anxious", "anxiety", "worry", "worried", "panic", "scared", "fear", "afraid"]) and not active_fear:
                    return "neutral"
                if label == "sadness" and any(kw in tl and is_negated(tl, kw) for kw in ["sad", "depressed", "cry", "miserable", "lonely", "hopeless"]) and not active_sadness:
                    return "neutral"
                if label == "anger" and any(kw in tl and is_negated(tl, kw) for kw in ["angry", "mad", "rage", "frustrated"]) and not active_anger:
                    return "neutral"
                if label == "joy" and any(kw in tl and is_negated(tl, kw) for kw in ["happy", "joy", "glad", "good"]) and not active_joy:
                    return "neutral"
                
                # If there's a negated feeling in general and HF returns a stress/fear/sadness/surprise label,
                # let's be conservative and return neutral if the text doesn't contain other active feelings.
                if label in ["fear", "sadness", "anger", "surprise"] and has_negated_feeling:
                    active_feelings = any(f in tl and not is_negated(tl, f) for f in ["anxious", "anxiety", "stressed", "stress", "worried", "worry", "sad", "depressed", "overwhelmed", "angry", "frustrated"])
                    if not active_feelings:
                        return "neutral"
                
                return label
        except Exception as e:
            print(f"[HF Emotion Error] {e}")

    # Fallback heuristic
    txt = text.lower()
    
    def find_active_emotion(pattern: str, text: str) -> bool:
        for match in re.finditer(pattern, text):
            word = match.group(0)
            # If a core feeling is negated, also ignore generic topics to prevent false positives
            if has_negated_feeling and word in ["exams", "assignments", "deadline", "pressure", "exam pressure"]:
                continue
            if not is_negated(text, word):
                return True
        return False

    if find_active_emotion(r'\b(sad|depressed|cry|tears|miserable|lonely|heartbroken|hopeless)\b', txt):
        return "sadness"
    if find_active_emotion(r'\b(anxious|nervous|worry|worried|panic|scared|fear|afraid|terrified)\b', txt):
        return "fear"
    if find_active_emotion(r'\b(angry|mad|furious|rage|hate|annoyed|frustrated)\b', txt):
        return "anger"
    if find_active_emotion(r'\b(happy|joy|glad|excited|great|awesome|wonderful|smile)\b', txt):
        return "joy"
    if find_active_emotion(r'\b(stress|stressed|overwhelmed|pressure|burden)\b', txt):
        return "stress"
    
    return "neutral"
