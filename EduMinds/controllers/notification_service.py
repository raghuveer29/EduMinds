"""
EduMinds AI - Notification Service
Handles business logic and authorization for notifications.
"""
import logging
from db import notification_repository as repo

logger = logging.getLogger(__name__)

def create_notification(recipient_username: str, title: str, message: str, notification_type: str, sender_username: str = None, reference_id: int = None, action_url: str = None) -> dict:
    notif_id = repo.create_notification(recipient_username, title, message, notification_type, sender_username, reference_id, action_url)
    
    # Emit real-time notification to the intended recipient only
    if recipient_username != sender_username:
        from sockets import socketio
        unread_notifs = repo.get_unread_notifications(recipient_username)
        new_notif = next((n for n in unread_notifs if n['id'] == notif_id), None)
        if new_notif:
            socketio.emit('new_notification', {
                'notification': new_notif,
                'unread_count': len(unread_notifs)
            }, room=recipient_username)

    return {"success": True, "id": notif_id}

def get_notifications(username: str) -> dict:
    notifs = repo.get_notifications(username)
    return {"success": True, "notifications": notifs}

def get_unread_notifications(username: str) -> dict:
    notifs = repo.get_unread_notifications(username)
    return {"success": True, "notifications": notifs, "count": len(notifs)}

def mark_notification_read(notification_id: int, username: str) -> dict:
    # Verify ownership before marking read
    notifs = repo.get_notifications(username)
    if not any(n['id'] == notification_id for n in notifs):
        logger.warning(f"Unauthorized mark_read attempt by {username} on notification {notification_id}")
        return {"success": False, "error": "Notification not found or unauthorized"}
        
    repo.mark_notification_read(notification_id)
    return {"success": True}

def mark_all_notifications_read(username: str) -> dict:
    repo.mark_all_notifications_read(username)
    return {"success": True}

def delete_notification(notification_id: int, username: str) -> dict:
    # Verify ownership before deletion
    notifs = repo.get_notifications(username)
    if not any(n['id'] == notification_id for n in notifs):
        logger.warning(f"Unauthorized delete attempt by {username} on notification {notification_id}")
        return {"success": False, "error": "Notification not found or unauthorized"}
        
    repo.delete_notification(notification_id)
    return {"success": True}

def delete_read_notifications(username: str) -> dict:
    repo.delete_read_notifications(username)
    return {"success": True}

def delete_all_notifications(username: str) -> dict:
    repo.delete_all_notifications(username)
    return {"success": True}
