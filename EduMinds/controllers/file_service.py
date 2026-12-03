"""
EduMinds AI - File Service
Handles secure file uploads for the chat system.
"""
import os
import uuid
import magic
import logging
from werkzeug.utils import secure_filename

logger = logging.getLogger(__name__)

UPLOAD_FOLDER = 'instance/uploads/chats/'
ALLOWED_MIME_TYPES = {'image/jpeg', 'image/png', 'image/webp', 'application/pdf'}
MAX_FILE_SIZE = 5 * 1024 * 1024 # 5 MB

# Ensure directory exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def handle_upload(file_obj) -> dict:
    if not file_obj:
        return {"success": False, "error": "No file provided"}

    file_obj.seek(0, os.SEEK_END)
    file_size = file_obj.tell()
    if file_size > MAX_FILE_SIZE:
        return {"success": False, "error": "File size exceeds 5MB limit"}
        
    file_obj.seek(0)
    
    # Read first 2048 bytes for magic
    file_head = file_obj.read(2048)
    mime_type = magic.from_buffer(file_head, mime=True)
    if mime_type not in ALLOWED_MIME_TYPES:
        return {"success": False, "error": f"Invalid file type: {mime_type}"}
        
    file_obj.seek(0)
    
    original_filename = secure_filename(file_obj.filename)
    ext = os.path.splitext(original_filename)[1]
    
    unique_filename = f"{uuid.uuid4().hex}{ext}"
    file_path = os.path.join(UPLOAD_FOLDER, unique_filename)
    
    try:
        file_obj.save(file_path)
        logger.info(f"File uploaded successfully: {unique_filename} ({file_size} bytes)")
        return {
            "success": True,  
            "file_name": original_filename,
            "file_path": file_path,
            "file_size": file_size,
            "mime_type": mime_type
        }
    except Exception as e:
        return {"success": False, "error": str(e)}
