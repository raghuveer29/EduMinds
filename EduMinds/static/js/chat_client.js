// EduMinds AI - Chat Client
// Requires Socket.IO to be loaded before this script

const socket = io();

// Store current conversation state
let currentConversationId = null;
let currentUsername = null; 

// Setup Connection
socket.on('connect', () => {
    console.log('Connected to Chat System via Socket.IO');
});

socket.on('disconnect', () => {
    console.log('Disconnected from Chat System');
});

// Presence & Typing Events
let typingTimeout = null;

function emitTypingStart(conversationId) {
    socket.emit('typing_start', { conversation_id: conversationId });
    clearTimeout(typingTimeout);
    typingTimeout = setTimeout(() => {
        socket.emit('typing_stop', { conversation_id: conversationId });
    }, 3000);
}

socket.on('typing', (data) => {
    if (data.conversation_id == currentConversationId) {
        const indicator = document.getElementById('typing-indicator');
        if(indicator) indicator.style.display = 'block';
    }
});

socket.on('typing_stop', (data) => {
    if (data.conversation_id == currentConversationId) {
        const indicator = document.getElementById('typing-indicator');
        if(indicator) indicator.style.display = 'none';
    }
});

// Messaging
function sendMessage(conversationId, content, type='text') {
    socket.emit('send_message', {
        conversation_id: conversationId,
        content: content,
        message_type: type
    });
}

socket.on('new_message', (data) => {
    if (data.conversation_id == currentConversationId) {
        appendMessageToDOM(data);
        // Automatically mark as read if chat is open
        socket.emit('mark_read', { conversation_id: currentConversationId });
    } else {
        // Show notification or update badge
        updateUnreadBadge();
    }
});

socket.on('message_sent', (data) => {
    // Update the message status in the DOM to 'sent'
    console.log("Message sent:", data);
});

socket.on('message_read', (data) => {
    // Update double checks in DOM
    console.log("Messages read:", data);
});

// Notifications
socket.on('notification', (data) => {
    updateUnreadBadge();
    // Show toast or UI alert
    console.log("New Notification:", data);
});

function updateUnreadBadge() {
    fetch('/api/notifications/unread')
        .then(r => r.json())
        .then(data => {
            if(data.success) {
                const count = data.notifications.length;
                const badge = document.getElementById('notification-badge');
                if (badge) {
                    badge.innerText = count;
                    badge.style.display = count > 0 ? 'inline-block' : 'none';
                }
            }
        });
}

// Helper to render messages
function appendMessageToDOM(msg) {
    const chatBox = document.getElementById('chat-box');
    if (!chatBox) return;
    
    const div = document.createElement('div');
    const isSelf = msg.sender_username === currentUsername;
    div.className = isSelf ? 'flex justify-end mb-2' : 'flex justify-start mb-2';
    
    let contentHtml = `<p>${msg.content}</p>`;
    if (msg.message_type === 'file' && msg.attachment) {
        contentHtml += `<a href="/static/uploads/chats/${msg.attachment.file_name}" target="_blank" class="text-blue-200 underline text-sm block mt-1">Download File</a>`;
    }

    div.innerHTML = `
        <div class="${isSelf ? 'bg-primary-600' : 'bg-gray-700'} text-white p-3 rounded-lg max-w-xs shadow-md">
            ${contentHtml}
        </div>
    `;
    
    chatBox.appendChild(div);
    chatBox.scrollTop = chatBox.scrollHeight;
}
