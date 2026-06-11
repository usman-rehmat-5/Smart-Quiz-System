console.log("Quiz.js Loaded");

function startTimer(durationMinutes, display, onFinish) {
  let duration = durationMinutes * 60;
  const interval = setInterval(() => {
    const minutes = Math.floor(duration / 60);
    const seconds = duration % 60;
    display.textContent = `${minutes}:${seconds.toString().padStart(2,'0')}`;
    if (duration <= 0) {
      clearInterval(interval);
      if (onFinish) onFinish();
    }
    duration--;
  }, 1000);
  return interval;
}

let warnings = 0;
const WARN_LIMIT = 2;

function sendWarning(reason) {
  warnings++;
  console.warn("Cheating warning:", reason, "count=", warnings);

  fetch('/student/cheat_warn', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({reason: reason, warning_no: warnings})
  });

  if (warnings > WARN_LIMIT) {
    fetch('/student/auto_submit', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({reason: 'auto_submit_due_to_warnings'})
    }).then(() => {
      alert('Auto-submitted due to suspicious activity.');
      window.location.href = '/student/results';
    });
  } else {
    alert('Warning: Suspicious activity detected (' + warnings + '). Repeated warnings will lead to auto-submit.');
  }
}

document.addEventListener('visibilitychange', () => {
  if (document.hidden) {
    sendWarning('tab_hidden');
  }
});

window.addEventListener('blur', () => {
  sendWarning('window_blur');
});

document.addEventListener('contextmenu', (e) => e.preventDefault());
document.addEventListener('copy', (e) => {
  e.preventDefault();
  sendWarning('copy_attempt');
});

window.addEventListener('beforeunload', function (e) {
  const msg = "Quiz is in progress. Leaving will submit your attempt.";
  e.returnValue = msg;
  return msg;
});
