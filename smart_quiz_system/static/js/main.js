console.log("Main JS Loaded");

document.addEventListener('DOMContentLoaded', function(){
  // flash auto hide
  setTimeout(()=> {
    document.querySelectorAll('.flash, #flash-message').forEach(el => el.style.display='none');
  }, 4000);
});

// ---- Timer logic ----
function startQuizTimer(totalMinutes, onFinish) {
  const totalSeconds = totalMinutes * 60;
  let remaining = totalSeconds;
  const el = document.getElementById('quiz-timer');

  function tick() {
    if (remaining <= 0) {
      if (onFinish) onFinish();
      return;
    }
    remaining -= 1;
    const m = Math.floor(remaining / 60);
    const s = remaining % 60;
    if (el) el.innerText = `${m.toString().padStart(2,'0')}:${s.toString().padStart(2,'0')}`;
  }

  tick();
  const interval = setInterval(() => {
    tick();
    if (remaining <= 0) {
      clearInterval(interval);
    }
  }, 1000);

  return {
    stop: () => clearInterval(interval),
    remainingSeconds: () => remaining
  };
}

// ---- Cheating detection ----
(function(){
  let switches = 0;
  let blurAt = null;
  let startTs = Date.now();
  let attemptId = document.getElementById('attempt_id') ? document.getElementById('attempt_id').value : null;

  document.addEventListener('visibilitychange', function(){
    if (document.hidden) {
      switches += 1;
      blurAt = Date.now();
      notifyCheat(switches, 'Tab switched or minimized');
    }
  });

  window.addEventListener('blur', function(){
    switches += 1;
    notifyCheat(switches, 'Window lost focus');
  });

  window.addEventListener('load', function(){
    const form = document.getElementById('quiz-form');
    if (form) {
      form.addEventListener('submit', function(e){
        const elapsed = Math.floor((Date.now() - startTs) / 1000);
        const expectedSeconds = parseInt(form.dataset.expectedSeconds || 0);
        if (expectedSeconds > 0 && elapsed < Math.max(10, Math.floor(expectedSeconds * 0.2))) {
          notifyCheat(99, 'Completed suspiciously fast');
        }
      });
    }
  });

  document.addEventListener('contextmenu', function(e){
    if (document.body.dataset.quizing === '1') {
      e.preventDefault();
    }
  });
  document.addEventListener('copy', function(e){
    if (document.body.dataset.quizing === '1') e.preventDefault();
  });
  document.addEventListener('cut', function(e){
    if (document.body.dataset.quizing === '1') e.preventDefault();
  });

  function notifyCheat(warning_no, message) {
    if (!attemptId) return;
    fetch(`/student/attempt/${attemptId}/cheat-warning`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ warning_no: warning_no, message: message })
    })
    .then(r => r.json())
    .then(data => {
      if (data && data.action === 'auto_submitted') {
        alert('System detected repeated suspicious activity — your quiz was auto-submitted.');
        window.location.href = '/student/results';
      } else {
        console.warn('Cheat logged:', message);
      }
    })
    .catch(err => console.error(err));
  }

})();

function postJSON(url, data) {
  return fetch(url, {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify(data)
  }).then(r=>r.json()).catch(e=>{console.error(e);});
}

// TIMER (call from solve_quiz.html by initQuiz(totalSeconds, attemptId))
let quizTimerInterval = null;
function initQuiz(totalSeconds, attemptId, autoSubmitUrl) {
  const timerEl = document.getElementById('quiz-timer');
  let seconds = totalSeconds || 0;
  function update() {
    const mm = Math.floor(seconds/60).toString().padStart(2,'0');
    const ss = (seconds%60).toString().padStart(2,'0');
    if (timerEl) timerEl.innerText = `${mm}:${ss}`;
    if (seconds<=0) {
      if (quizTimerInterval) clearInterval(quizTimerInterval);
      if (autoSubmitUrl) {
        const form = document.getElementById('quiz-form');
        if (form) {
          const inp = document.createElement('input');
          inp.type = 'hidden'; inp.name = 'auto_submitted'; inp.value = '1';
          form.appendChild(inp);
          form.submit();
        } else {
          postJSON(autoSubmitUrl, {attempt_id: attemptId, reason: 'time_up'});
        }
      }
    }
    seconds--;
  }
  update();
  quizTimerInterval = setInterval(update, 1000);
}

// CHEATING DETECTION (tab switch, visibilitychange, minimize)
let warnCount = 0;
let lastVisibility = document.visibilityState;

function setupCheatingDetection(attemptId) {
  if (!attemptId) return;

  document.addEventListener('visibilitychange', function(){
    if (document.visibilityState !== 'visible') {
      warnCount++;
      sendWarning(attemptId, 'Tab switched or minimized');
    }
    lastVisibility = document.visibilityState;
  });

  window.addEventListener('beforeunload', function(e){
    navigator.sendBeacon && navigator.sendBeacon('/student/api/cheating-warning', JSON.stringify({attempt_id: attemptId, message:'page_unload'}));
  });

  document.addEventListener('copy', function(e){
    warnCount++;
    sendWarning(attemptId, 'Copy action detected');
  });

  window.quizStartTime = Date.now();
}

function sendWarning(attemptId, message) {
  const payload = {attempt_id: attemptId, message: message};
  postJSON('/student/api/cheating-warning', payload).then(res=>{
    if (res && res.warnings >= 3) {
      alert('Multiple suspicious actions detected. Your attempt will be auto-submitted.');
      const form = document.getElementById('quiz-form');
      if (form) { form.submit(); }
    } else {
      console.warn('Cheating warning sent', res);
    }
  });
}
