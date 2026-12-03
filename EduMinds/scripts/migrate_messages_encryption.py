"""
EduMinds AI - Controlled Message Encryption Migration Script

Migrates legacy plaintext messages in `messages.content` and `human_chats.message`
to Fernet ciphertext tokens using config.encrypt_message().

IMPORTANT:
- Preserves all message IDs, sender usernames, conversation IDs, and timestamps.
- Idempotent: Skips messages that are already encrypted (starting with Fernet prefix 'gAAAAA').
- Safe: Never logs or prints plaintext message contents to output.
- Execution requires explicit manual invocation:
    py -3.10 scripts/migrate_messages_encryption.py
"""
import sys
import os

# Add parent directory to sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from db.core import get_connection
from config import encrypt_message

def migrate_messages(dry_run: bool = False):
    conn = get_connection()
    c = conn.cursor()

    # 1. Migrate real-time `messages` table
    c.execute("SELECT id, content FROM messages")
    rows = c.fetchall()
    migrated_messages = 0
    skipped_messages = 0

    for r in rows:
        msg_id = r["id"]
        content = r["content"] or ""
        if content and not content.startswith("gAAAAA"):
            encrypted = encrypt_message(content)
            if not dry_run:
                c.execute("UPDATE messages SET content = ? WHERE id = ?", (encrypted, msg_id))
            migrated_messages += 1
        else:
            skipped_messages += 1

    # 2. Migrate legacy `human_chats` table
    c.execute("SELECT id, message FROM human_chats")
    hc_rows = c.fetchall()
    migrated_human_chats = 0
    skipped_human_chats = 0

    for r in hc_rows:
        hc_id = r["id"]
        msg = r["message"] or ""
        if msg and not msg.startswith("gAAAAA"):
            encrypted = encrypt_message(msg)
            if not dry_run:
                c.execute("UPDATE human_chats SET message = ? WHERE id = ?", (encrypted, hc_id))
            migrated_human_chats += 1
        else:
            skipped_human_chats += 1

    if not dry_run:
        conn.commit()
    conn.close()

    print("=== MESSAGE ENCRYPTION MIGRATION SUMMARY ===")
    print(f"Mode: {'DRY RUN (No changes saved)' if dry_run else 'LIVE EXECUTION'}")
    print(f"Table 'messages': {migrated_messages} encrypted, {skipped_messages} skipped (already encrypted or empty)")
    print(f"Table 'human_chats': {migrated_human_chats} encrypted, {skipped_human_chats} skipped (already encrypted or empty)")

if __name__ == "__main__":
    dry_run = "--dry-run" in sys.argv
    migrate_messages(dry_run=dry_run)
