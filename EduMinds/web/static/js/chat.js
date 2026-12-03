const log   = document.getElementById('chatLog');
const input = document.getElementById('chatInput');

function bubble(text, who){
  const wrap = document.createElement('div');
  wrap.className = 'flex ' + (who === 'user' ? 'justify-end' : 'justify-start');
  const b = document.createElement('div');
  b.className = 'max-w-[80%] md:max-w-[65%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ' +
    (who === 'user'
      ? 'bg-brand-500 text-white rounded-br-sm'
      : 'bg-ink-800 border border-ink-700 text-slate-100 rounded-bl-sm');
  b.textContent = text;
  wrap.appendChild(b);
  log.appendChild(wrap);
  log.scrollTop = log.scrollHeight;
  return wrap;
}

function typingBubble(){
  const wrap = document.createElement('div');
  wrap.className = 'flex justify-start';
  wrap.innerHTML = '<div class="rounded-2xl px-4 py-3 bg-ink-800 border border-ink-700 typing"><span></span><span></span><span></span></div>';
  log.appendChild(wrap);
  log.scrollTop = log.scrollHeight;
  return wrap;
}

async function sendMessage(e){
  e.preventDefault();
  const text = input.value.trim();
  if(!text) return false;
  input.value = '';
  bubble(text, 'user');
  const t = typingBubble();
  try{
    const endpoint = (typeof CHAT_TYPE !== 'undefined' && CHAT_TYPE === 'counselor') ? '/api/chat/send' : '/student/chat/send';
    const res = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({message: text, chat_type: window.CHAT_TYPE || 'counselor'}),
    });
    const data = await res.json();
    t.remove();
    if(data.crisis){
      bubble('⚠️ It sounds like you may be in distress. If you are in immediate danger, please contact a local crisis line right away.', 'ai');
    }
    bubble(data.reply || '(no reply)', 'ai');
    if(data.emotion){
      const badge = document.getElementById('emotionBadge');
      if(badge){ badge.textContent = 'Detected: ' + data.emotion; badge.classList.remove('hidden'); }
    }
  }catch(err){
    t.remove();
    bubble('Sorry, something went wrong. ' + err, 'ai');
  }
  return false;
}

async function clearChat(chat_type){
  if(!confirm('Clear chat history?')) return;
  await fetch('/student/chat/clear', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({chat_type})});
  location.reload();
}

async function uploadEmotion(){
  const f = document.getElementById('emotionFile').files[0];
  if(!f) return;
  const fd = new FormData(); fd.append('photo', f);
  const res = await fetch('/student/emotion/upload', {method:'POST', body: fd});
  const data = await res.json();
  const badge = document.getElementById('emotionBadge');
  if(badge){ badge.textContent = 'Photo emotion: ' + (data.emotion || 'unknown'); badge.classList.remove('hidden'); }
}
