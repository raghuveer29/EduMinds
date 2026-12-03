"""
EduMinds AI – Intelligent Student Mentoring System
Final Year AI Project | Entry Point

AI Architecture:
  - Emotion Detection : j-hartmann/emotion-english-distilroberta-base (HuggingFace)
  - Retrieval (RAG)   : Semantic search via sentence-transformers + FAISS
                        (falls back to TF-IDF if dependencies unavailable)
  - Fallback          : Rule-based keyword NLP (fully offline)
  - Optional APIs     : Google Gemini / OpenAI
  - Risk Scoring      : Rule-based multi-factor student risk engine
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database_manager
from ui.login_screen import LoginScreen


def main():
    print("🎓 EduMinds AI — Intelligent Student Mentoring System")
    print("=" * 55)
    print("Initializing database...")
    database_manager.init_db()
    print("✅ Database ready.")
    print("Starting application...")
    app = LoginScreen()
    app.mainloop()


if __name__ == "__main__":
    main()
