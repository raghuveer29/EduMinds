"""
EduMinds AI - Notifications HTTP Routes
Handles fetching and updating notifications via REST API endpoints.
"""
from flask import Blueprint, jsonify, session, render_template
from web.routes.auth import login_required
from controllers import notification_service

notifications_bp = Blueprint('notifications_bp', __name__)

@notifications_bp.route('/notifications', methods=['GET'])
@login_required()
def notifications_page():
    """Render the dedicated notifications page."""
    return render_template('notifications.html')

@notifications_bp.route('/api/notifications', methods=['GET'])
@login_required()
def get_notifications():
    """Return all notifications for the currently logged-in user."""
    result = notification_service.get_notifications(session['username'])
    return jsonify(result)

@notifications_bp.route('/api/notifications/unread', methods=['GET'])
@login_required()
def get_unread():
    """Return only unread notifications and the unread count."""
    result = notification_service.get_unread_notifications(session['username'])
    return jsonify(result)

@notifications_bp.route('/api/notifications/read/<int:notification_id>', methods=['POST'])
@login_required()
def mark_read(notification_id):
    """Mark a single notification as read after verifying ownership."""
    result = notification_service.mark_notification_read(notification_id, session['username'])
    if not result['success']:
        return jsonify(result), 403
    return jsonify(result)

@notifications_bp.route('/api/notifications/read-all', methods=['POST'])
@login_required()
def mark_all_read():
    """Mark every notification for the logged-in user as read."""
    result = notification_service.mark_all_notifications_read(session['username'])
    return jsonify(result)

@notifications_bp.route('/api/notifications/<int:notification_id>', methods=['DELETE'])
@login_required()
def delete_notification(notification_id):
    """Delete a notification after verifying ownership."""
    result = notification_service.delete_notification(notification_id, session['username'])
    if not result['success']:
        return jsonify(result), 403
    return jsonify(result)

@notifications_bp.route('/api/notifications/read', methods=['DELETE'])
@login_required()
def delete_read():
    """Delete all read notifications for the logged-in user."""
    result = notification_service.delete_read_notifications(session['username'])
    return jsonify(result)

@notifications_bp.route('/api/notifications/all', methods=['DELETE'])
@login_required()
def delete_all():
    """Delete all notifications for the logged-in user."""
    result = notification_service.delete_all_notifications(session['username'])
    return jsonify(result)
