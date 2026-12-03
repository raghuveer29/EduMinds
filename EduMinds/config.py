"""
EduMinds AI – Configuration
Load API keys from environment variables or .env file.
Centralizes paths and constants, including message encryption primitives.
"""
import os
import base64
import hashlib
import logging
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)

# Base directories
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "eduminds.db"
DATASET_PATH = DATA_DIR / "dataset.json"

# Load environment variables
try:
    from dotenv import load_dotenv
    env_path = BASE_DIR / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
    else:
        load_dotenv()
except ImportError:
    pass  # dotenv optional; keys can be set directly in env

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL   = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
GEMINI_TIMEOUT = int(os.getenv("GEMINI_TIMEOUT", "45"))
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
GROK_API_KEY   = os.getenv("GROK_API_KEY", "")
GROK_MODEL     = os.getenv("GROK_MODEL", "openai/gpt-oss-20b")

# ── SMTP Email Configuration ──────────────────────────────────────────
SMTP_HOST     = os.getenv("SMTP_HOST", "")
SMTP_PORT     = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_SENDER   = os.getenv("SMTP_SENDER", "noreply@eduminds.ai")


# ── Human Message Encryption Primitives ──────────────────────────────
_cipher_instance = None

def _derive_fernet_key(secret_str: str) -> bytes:
    """Derives a deterministic 32-byte URL-safe base64 key for Fernet using SHA-256."""
    raw_hash = hashlib.sha256(secret_str.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(raw_hash)

def get_chat_cipher() -> Fernet:
    """Initializes and returns the singleton Fernet cipher suite."""
    global _cipher_instance
    if _cipher_instance is not None:
        return _cipher_instance

    enc_key = os.getenv("EDUMINDS_MESSAGE_ENCRYPTION_KEY")
    master_secret = os.getenv("EDUMINDS_SECRET")

    if enc_key:
        try:
            fernet_key = enc_key.encode("utf-8") if isinstance(enc_key, str) else enc_key
            _cipher_instance = Fernet(fernet_key)
            return _cipher_instance
        except Exception:
            fernet_key = _derive_fernet_key(enc_key)
            _cipher_instance = Fernet(fernet_key)
            return _cipher_instance
    elif master_secret:
        fernet_key = _derive_fernet_key(master_secret)
        _cipher_instance = Fernet(fernet_key)
        return _cipher_instance
    else:
        raise ValueError("Neither EDUMINDS_MESSAGE_ENCRYPTION_KEY nor EDUMINDS_SECRET environment variable is configured.")

def encrypt_message(plaintext: str) -> str:
    """Encrypts plaintext string into a Fernet ciphertext token."""
    if not plaintext:
        return ""
    try:
        cipher = get_chat_cipher()
        encrypted_bytes = cipher.encrypt(plaintext.encode("utf-8"))
        return encrypted_bytes.decode("utf-8")
    except Exception as e:
        logger.error("Failed to encrypt message.")
        raise RuntimeError("Message encryption failed.") from e

def decrypt_message(ciphertext: str) -> str:
    """Decrypts a Fernet ciphertext token into plaintext string safely."""
    if not ciphertext:
        return ""
    try:
        cipher = get_chat_cipher()
        decrypted_bytes = cipher.decrypt(ciphertext.encode("utf-8"))
        return decrypted_bytes.decode("utf-8")
    except InvalidToken:
        logger.warning("Invalid or tampered ciphertext token.")
        return "[Encrypted Message - Unable to Decrypt]"
    except Exception as e:
        logger.error("Failed to decrypt message.")
        return "[Encrypted Message - Error]"
