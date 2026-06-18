/* ============================================================
   AyuSutra — consult.js
   Consultation form: sex button toggle, validation, submission
   ============================================================ */

/* ── Sex Button Toggle ──────────────────────────────────────── */
let selectedSex = '';

document.querySelectorAll('.c-sex-btn').forEach(btn => {
  btn.addEventListener('click', function () {
    document.querySelectorAll('.c-sex-btn').forEach(b => b.classList.remove('selected'));
    this.classList.add('selected');
    selectedSex = this.dataset.value;
    document.getElementById('cSex').value = selectedSex;
    clearErr('err-sex');
  });
});

/* ── Char Counter ───────────────────────────────────────────── */
const msgArea  = document.getElementById('cMessage');
const charSpan = document.getElementById('charCount');

msgArea.addEventListener('input', function () {
  charSpan.textContent = this.value.length;
});

/* ── Toast ──────────────────────────────────────────────────── */
let toastTimer;

function showToast(message, type = 'success') {
  const toast = document.getElementById('consultToast');
  const icon  = document.getElementById('consultToastIcon');
  const msg   = document.getElementById('consultToastMsg');

  toast.className   = `show ${type}`;
  icon.textContent  = type === 'success' ? '✅' : '❌';
  msg.textContent   = message;

  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.className = ''; }, 5000);
}

/* ── Field Error Helpers ────────────────────────────────────── */
function showErr(id, msg) {
  const el = document.getElementById(id);
  if (el) el.textContent = msg;
}

function clearErr(id) {
  const el = document.getElementById(id);
  if (el) el.textContent = '';
}

function markGroupInvalid(groupId) {
  const el = document.getElementById(groupId);
  if (el) el.querySelector('input, select, textarea')?.classList.add('error');
}

function markGroupValid(groupId) {
  const el = document.getElementById(groupId);
  if (el) el.querySelectorAll('input, select, textarea').forEach(i => i.classList.remove('error'));
}

/* ── Live Blur Validation ───────────────────────────────────── */
document.getElementById('cName').addEventListener('blur', function () {
  if (!this.value.trim()) {
    this.classList.add('error');
    showErr('err-name', 'Please enter your full name.');
  } else {
    this.classList.remove('error');
    clearErr('err-name');
  }
});

document.getElementById('cAge').addEventListener('blur', function () {
  const v = parseInt(this.value);
  if (isNaN(v) || v < 1 || v > 120) {
    this.classList.add('error');
    showErr('err-age', 'Enter a valid age between 1 and 120.');
  } else {
    this.classList.remove('error');
    clearErr('err-age');
  }
});

document.getElementById('cEmail').addEventListener('blur', function () {
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(this.value.trim())) {
    this.classList.add('error');
    showErr('err-email', 'Please enter a valid email address.');
  } else {
    this.classList.remove('error');
    clearErr('err-email');
  }
});

/* ── Form Submit ────────────────────────────────────────────── */
document.getElementById('consultForm').addEventListener('submit', async function (e) {
  e.preventDefault();
  let valid = true;

  /* Name */
  const name = document.getElementById('cName').value.trim();
  if (!name) {
    document.getElementById('cName').classList.add('error');
    showErr('err-name', 'Please enter your full name.');
    valid = false;
  } else {
    document.getElementById('cName').classList.remove('error');
    clearErr('err-name');
  }

  /* Age */
  const ageVal = parseInt(document.getElementById('cAge').value);
  if (isNaN(ageVal) || ageVal < 1 || ageVal > 120) {
    document.getElementById('cAge').classList.add('error');
    showErr('err-age', 'Enter a valid age between 1 and 120.');
    valid = false;
  } else {
    document.getElementById('cAge').classList.remove('error');
    clearErr('err-age');
  }

  /* Email */
  const email = document.getElementById('cEmail').value.trim();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    document.getElementById('cEmail').classList.add('error');
    showErr('err-email', 'Please enter a valid email address.');
    valid = false;
  } else {
    document.getElementById('cEmail').classList.remove('error');
    clearErr('err-email');
  }

  /* Sex */
  if (!selectedSex) {
    showErr('err-sex', 'Please select your sex.');
    valid = false;
  } else {
    clearErr('err-sex');
  }

  /* Disease */
  const disease = document.querySelector('input[name="cDisease"]:checked')?.value;
  if (!disease) {
    showErr('err-disease', 'Please select a condition.');
    valid = false;
  } else {
    clearErr('err-disease');
  }

  if (!valid) {
    showToast('Please fill in all required fields correctly.', 'error');
    return;
  }

  /* Message */
  const message = document.getElementById('cMessage').value.trim();

  /* Loading state */
  const btn        = document.getElementById('cSubmitBtn');
  const btnContent = document.getElementById('cBtnContent');
  btn.disabled     = true;
  btnContent.innerHTML = '<span class="c-spinner"></span> Submitting…';

  try {
    const res = await fetch('/consult', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({
        name,
        age:     ageVal,
        sex:     selectedSex,
        disease,
        email,
        message,
      }),
    });

    const data = await res.json();

    if (res.ok && data.success) {
      /* Show success state */
      document.getElementById('consultForm').style.display = 'none';
      const successEl = document.getElementById('cSuccessState');
      successEl.classList.add('show');
      successEl.style.display = 'block';
      showToast(data.message, 'success');
    } else {
      const detail = data.detail
        || (data.errors && data.errors.map(e => e.message).join(' '))
        || 'Something went wrong. Please try again.';
      showToast(detail, 'error');
    }
  } catch (err) {
    showToast('Network error. Please check your connection and try again.', 'error');
  } finally {
    btn.disabled     = false;
    btnContent.innerHTML = 'Request Consultation ✦';
  }
});
