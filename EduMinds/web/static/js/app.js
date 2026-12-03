// ===========================================================================
// EduMinds AI - shared app shell behavior
// ===========================================================================

// -- Desktop sidebar collapse (icon rail), persisted -------------------------
function toggleSidebar(){
  const sb = document.getElementById('sidebar'); if(!sb) return;
  const next = sb.getAttribute('data-collapsed') !== 'true';
  sb.setAttribute('data-collapsed', String(next));
  try{ localStorage.setItem('eduminds.sb', next ? '1' : '0'); }catch(e){}
}
(function(){
  try{
    const v = localStorage.getItem('eduminds.sb');
    if(v === '1'){ const sb=document.getElementById('sidebar'); if(sb) sb.setAttribute('data-collapsed','true'); }
  }catch(e){}
})();

// -- Mobile sidebar drawer ---------------------------------------------------
function toggleMobileSidebar(open) {
  const sb = document.getElementById('sidebar');
  const backdrop = document.getElementById('mobileBackdrop');
  if (!sb || !backdrop) return;
  if (open) {
    sb.classList.add('mobile-open');
    backdrop.classList.remove('hidden');
    document.body.style.overflow = 'hidden';
  } else {
    sb.classList.remove('mobile-open');
    backdrop.classList.add('hidden');
    document.body.style.overflow = '';
  }
}
// Close mobile drawer automatically if the viewport grows past the mobile breakpoint
window.addEventListener('resize', () => {
  if (window.innerWidth >= 1024) toggleMobileSidebar(false);
});

// -- Mood dialog (dashboard) -------------------------------------------------
function openMoodPicker(){ const d=document.getElementById('moodDialog'); if(d) d.showModal(); }
async function submitMood(){
  const mood = +document.getElementById('moodValue').value;
  const note = document.getElementById('moodNote').value.trim();
  await fetch('/student/mood', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({mood, note})});
  document.getElementById('moodDialog').close(); location.reload();
}

// -- Counselor request dialog ------------------------------------------------
function openCounselorRequest(){ const d=document.getElementById('counselorDialog'); if(d) d.showModal(); }
async function submitCounselorRequest(){
  const reason = document.getElementById('reqReason').value.trim();
  const is_anonymous = document.getElementById('reqAnon').checked;
  await fetch('/student/request_counselor', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({reason, is_anonymous})});
  document.getElementById('counselorDialog').close();
  alert('Request sent - a counselor will respond soon.');
}

// -- Small utility: animate a number counting up (used on dashboard/profile stat cards) --
function countUp(el, to, opts) {
  if (!el) return;
  opts = opts || {};
  const duration = opts.duration || 900;
  const decimals = opts.decimals || 0;
  const start = 0;
  const startTime = performance.now();
  function tick(now) {
    const p = Math.min(1, (now - startTime) / duration);
    const eased = 1 - Math.pow(1 - p, 3);
    const val = start + (to - start) * eased;
    el.textContent = decimals ? val.toFixed(decimals) : Math.round(val).toLocaleString();
    if (p < 1) requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}
