"""
EduMinds AI - Notification Repository
Handles raw SQLite operations for notifications.
"""
from db.core import get_connection

def init_notifications_table():
    """Create the notifications table and necessary indexes if they do not exist."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recipient_username TEXT NOT NULL,
            sender_username TEXT,
            title TEXT,
            message TEXT,
            notification_type TEXT,
            reference_id INTEGER,
            action_url TEXT,
            is_read INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Add indexes for efficient querying
    c.execute("CREATE INDEX IF NOT EXISTS idx_notifications_recipient ON notifications(recipient_username)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_notifications_is_read ON notifications(is_read)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_notifications_created_at ON notifications(created_at)")
    conn.commit()
    conn.close()

def create_notification(recipient_username, title, message, notification_type, sender_username=None, reference_id=None, action_url=None):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        INSERT INTO notifications 
        (recipient_username, sender_username, title, message, notification_type, reference_id, action_url)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (recipient_username, sender_username, title, message, notification_type, reference_id, action_url))
    notification_id = c.lastrowid
    conn.commit()
    conn.close()
    return notification_id

def get_notifications(username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT * FROM notifications 
        WHERE recipient_username = ? 
        ORDER BY created_at DESC
    """, (username,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_unread_notifications(username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT * FROM notifications 
        WHERE recipient_username = ? AND is_read = 0 
        ORDER BY created_at DESC
    """, (username,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def mark_notification_read(notification_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notification_id,))
    conn.commit()
    conn.close()

def mark_all_notifications_read(username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE notifications SET is_read = 1 WHERE recipient_username = ?", (username,))
    conn.commit()
    conn.close()

def delete_notification(notification_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM notifications WHERE id = ?", (notification_id,))
    conn.commit()
    conn.close()

def delete_read_notifications(username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM notifications WHERE recipient_username = ? AND is_read = 1", (username,))
    conn.commit()
    conn.close()

def delete_all_notifications(username):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM notifications WHERE recipient_username = ?", (username,))
    conn.commit()
    conn.close()
