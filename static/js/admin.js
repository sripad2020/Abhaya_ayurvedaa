/* ============================================================
   AyuSutra — admin.js
   PIN gate, section navigation, data loading, charts, CRUD
   ============================================================ */

'use strict';

// Clear admin session if this is a fresh page load (not a reload/refresh)
try {
  const navEntries = performance.getEntriesByType('navigation');
  const isReload = navEntries.length > 0 && navEntries[0].type === 'reload';
  if (!isReload) {
    sessionStorage.removeItem('ayuAdmin');
    sessionStorage.removeItem('ayuAdminToken');
  }
} catch (e) {
  console.warn('Navigation timing check failed:', e);
}

// ── State ────────────────────────────────────────────────────
let allConsultations = [];
let allVisitors      = [];
let allContent       = [];
let allDoctors       = [];
let allPrograms      = [];
let analyticsData    = null;
let chartsBuilt      = false;
let currentSection   = 'overview';

// ── DOM refs ─────────────────────────────────────────────────
const pinGate    = document.getElementById('pinGate');
const adminShell = document.getElementById('adminShell');
const pinInput   = document.getElementById('pinInput');
const pinSubmit  = document.getElementById('pinSubmit');
const pinError   = document.getElementById('pinError');

// ── Clock ────────────────────────────────────────────────────
function updateClock() {
  const el = document.getElementById('aDateTime');
  if (el) el.textContent = new Date().toLocaleString('en-IN', {
    day: '2-digit', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit'
  });
}
setInterval(updateClock, 1000);
updateClock();

// ── PIN GATE ─────────────────────────────────────────────────
async function tryLogin() {
  const pin = pinInput.value.trim();
  if (!pin) { pinError.textContent = 'Please enter your PIN.'; return; }
  pinSubmit.textContent = 'Checking…';
  pinSubmit.disabled = true;
  try {
    const res  = await fetch('/api/admin/verify', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pin })
    });
    const data = await res.json();
    if (data.success) {
      sessionStorage.setItem('ayuAdminToken', data.token);
      sessionStorage.setItem('ayuAdmin', '1');
      pinGate.style.opacity = '0';
      pinGate.style.transition = 'opacity 0.5s';
      setTimeout(() => { pinGate.style.display = 'none'; }, 500);
      adminShell.classList.remove('hidden');
      loadSection('overview');
    } else {
      pinError.textContent = 'Incorrect PIN. Please try again.';
      pinInput.value = '';
      pinInput.focus();
    }
  } catch {
    pinError.textContent = 'Connection error. Is the server running?';
  } finally {
    pinSubmit.textContent = 'Unlock ✦';
    pinSubmit.disabled = false;
  }
}

pinSubmit.addEventListener('click', tryLogin);
pinInput.addEventListener('keydown', e => { if (e.key === 'Enter') tryLogin(); });

// Auto-login if session stored
if (sessionStorage.getItem('ayuAdmin') === '1') {
  pinGate.style.display = 'none';
  adminShell.classList.remove('hidden');
  setTimeout(() => loadSection('overview'), 100);
}

// Re-verify admin status when traversing history/bfcache
window.addEventListener('pageshow', (event) => {
  if (sessionStorage.getItem('ayuAdmin') !== '1') {
    pinGate.style.display = 'flex';
    pinGate.style.opacity = '1';
    adminShell.classList.add('hidden');
    const pinInputEl = document.getElementById('pinInput');
    const pinErrorEl = document.getElementById('pinError');
    if (pinInputEl) pinInputEl.value = '';
    if (pinErrorEl) pinErrorEl.textContent = '';
  }
});

// Logout
document.getElementById('adminLogout').addEventListener('click', () => {
  sessionStorage.removeItem('ayuAdmin');
  sessionStorage.removeItem('ayuAdminToken');
  location.reload();
});

// ── SECTION NAVIGATION ────────────────────────────────────────
document.querySelectorAll('.a-nav-item').forEach(item => {
  item.addEventListener('click', function () {
    switchSection(this.dataset.section);
    // Mobile: close sidebar
    document.getElementById('aSidebar').classList.remove('open');
  });
});

function switchSection(name) {
  document.querySelectorAll('.a-nav-item').forEach(n => n.classList.remove('active'));
  document.querySelectorAll('.a-section').forEach(s => s.classList.remove('active'));
  const navEl = document.querySelector(`[data-section="${name}"]`);
  const secEl = document.getElementById(`section-${name}`);
  if (navEl) navEl.classList.add('active');
  if (secEl) secEl.classList.add('active');
  const titles = { overview:'Overview', visitors:'Visitor Log', consultations:'Consultations', content:'Content Manager', doctors:'Doctors', programs:'Programs', leads:'Assessment Leads', analytics:'Analytics' };
  document.getElementById('aTopbarTitle').textContent = titles[name] || name;
  currentSection = name;
  loadSection(name);
}

// Mobile sidebar toggle
document.getElementById('aMenuToggle').addEventListener('click', () => {
  document.getElementById('aSidebar').classList.toggle('open');
});

// ── LOAD SECTION DATA ─────────────────────────────────────────
function loadSection(name) {
  if (name === 'overview')       loadOverview();
  else if (name === 'visitors')  loadVisitors();
  else if (name === 'consultations') loadConsultations();
  else if (name === 'content')   loadContent();
  else if (name === 'doctors')   loadDoctors();
  else if (name === 'programs')  loadPrograms();
  else if (name === 'leads')     loadLeads();
  else if (name === 'analytics') loadAnalytics();
}

// ── HELPERS ───────────────────────────────────────────────────
function fmtDate(iso) {
  if (!iso) return '—';
  try { return new Date(iso).toLocaleString('en-IN', { day:'2-digit', month:'short', year:'numeric', hour:'2-digit', minute:'2-digit' }); }
  catch { return iso.slice(0, 16); }
}
function shortDate(iso) {
  if (!iso) return '—';
  try { return new Date(iso).toLocaleDateString('en-IN', { day:'2-digit', month:'short', year:'numeric' }); }
  catch { return iso.slice(0,10); }
}
function esc(s) {
  return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

// ── OVERVIEW ──────────────────────────────────────────────────
async function loadOverview() {
  try {
    const headers = { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` };
    const [anRes, conRes, medRes, leadsRes] = await Promise.all([
      fetch('/api/analytics', { headers }),
      fetch('/api/admin/consultations?limit=5', { headers }),
      fetch('/api/admin/media?limit=1000', { headers }),
      fetch('/api/admin/assessment-results?limit=1', { headers })
    ]);
    const an    = await anRes.json();
    const con   = await conRes.json();
    const med   = await medRes.json();
    const leads = await leadsRes.json();

    if (an.success) {
      document.getElementById('kpi-today').textContent        = an.today_visits  ?? '—';
      document.getElementById('kpi-today-unique').textContent = `${an.today_unique ?? '—'} unique`;
      document.getElementById('kpi-total').textContent        = an.total_visits   ?? '—';
      document.getElementById('kpi-unique').textContent       = `${an.unique_users ?? '—'} unique users`;
      document.getElementById('kpi-consult').textContent      = an.total_consultations ?? '—';
      analyticsData = an;
      buildMiniVisitChart(an.daily?.slice(-14) || []);
      buildMiniCondChart(an.consultations_by_disease || []);
      buildTopPages(an.pages?.slice(0,5) || []);
    }
    if (med.success) {
      document.getElementById('kpi-media').textContent = med.items?.length ?? '—';
    }
    if (leads.success) {
      const leadsKpi = document.getElementById('kpi-leads');
      if (leadsKpi) leadsKpi.textContent = leads.total ?? '—';
    }
    if (con.success) {
      renderRecentConsults(con.consultations || []);
    }
  } catch (e) {
    console.error('Overview load failed:', e);
  }
}

function renderRecentConsults(rows) {
  const tbody = document.getElementById('recentConsultBody');
  if (!rows.length) {
    tbody.innerHTML = '<tr><td colspan="3" class="t-loading">No consultations yet.</td></tr>';
    return;
  }
  tbody.innerHTML = rows.slice(0,5).map((r, i) => `
    <tr>
      <td>${esc(r.name)}</td>
      <td>${esc(r.disease)}</td>
      <td>${shortDate(r.submitted_at)}</td>
    </tr>`).join('');
}

// ── VISITORS ──────────────────────────────────────────────────
let visitorPage = 1, visitorPageSize = 50;

async function loadVisitors() {
  if (allVisitors.length) { renderVisitorsTable(); return; }
  try {
    const res  = await fetch('/api/admin/visitors', { headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` } });
    const data = await res.json();
    allVisitors = data.visitors || [];
    renderVisitorsTable();
  } catch { document.getElementById('visitorsBody').innerHTML = '<tr><td colspan="5" class="t-loading">Failed to load.</td></tr>'; }
}

function renderVisitorsTable() {
  const q = (document.getElementById('visitorSearch').value || '').toLowerCase();
  const filtered = allVisitors.filter(v =>
    !q || v.page?.toLowerCase().includes(q) || v.ip?.includes(q)
  );
  const start = (visitorPage - 1) * visitorPageSize;
  const page  = filtered.slice(start, start + visitorPageSize);
  const tbody = document.getElementById('visitorsBody');
  if (!page.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="t-loading">No matching records.</td></tr>';
  } else {
    tbody.innerHTML = page.map((v, i) => `
      <tr>
        <td>${start + i + 1}</td>
        <td><code style="font-size:0.82rem;color:var(--saffron)">${esc(v.page)}</code></td>
        <td>${esc(v.ip || '—')}</td>
        <td style="max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:0.8rem;color:var(--text-muted)">${esc((v.user_agent||'').slice(0,80))}</td>
        <td>${fmtDate(v.timestamp)}</td>
      </tr>`).join('');
  }
  document.getElementById('visitorsPager').textContent =
    `Showing ${Math.min(start+1, filtered.length)}–${Math.min(start+visitorPageSize, filtered.length)} of ${filtered.length}`;
}

document.getElementById('visitorSearch').addEventListener('input', () => {
  visitorPage = 1; renderVisitorsTable();
});

// ── CONSULTATIONS ─────────────────────────────────────────────
let consultPage = 1, consultPageSize = 25;

async function loadConsultations() {
  const disease = document.getElementById('consultFilter').value;
  const params = new URLSearchParams();
  if (disease) params.set('disease', disease);
  const url = '/api/admin/consultations' + (params.toString() ? '?' + params.toString() : '');
  try {
    const res  = await fetch(url, { headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` } });
    const data = await res.json();
    allConsultations = data.consultations || [];
    renderConsultTable();
  } catch { document.getElementById('consultBody').innerHTML = '<tr><td colspan="9" class="t-loading">Failed to load.</td></tr>'; }
}

function renderConsultTable() {
  const q  = (document.getElementById('consultSearch').value || '').toLowerCase();
  const cf = (document.getElementById('consultFilter').value || '').toLowerCase();
  const filtered = allConsultations.filter(c =>
    (!q  || c.name?.toLowerCase().includes(q) || c.disease?.toLowerCase().includes(q) || c.email?.toLowerCase().includes(q)) &&
    (!cf || c.disease?.toLowerCase() === cf)
  );
  const start = (consultPage - 1) * consultPageSize;
  const page  = filtered.slice(start, start + consultPageSize);
  const tbody = document.getElementById('consultBody');
  if (!page.length) {
    tbody.innerHTML = '<tr><td colspan="8" class="t-loading">No matching records.</td></tr>';
  } else {
    tbody.innerHTML = page.map((c, i) => `
      <tr>
        <td>${start + i + 1}</td>
        <td><strong>${esc(c.name)}</strong></td>
        <td>${esc(c.age)}</td>
        <td>${esc(c.sex)}</td>
        <td><span class="status-badge" style="background:rgba(212,160,23,0.1);color:var(--gold-deep);border:1px solid rgba(212,160,23,0.25)">${esc(c.disease)}</span></td>
        <td><a href="mailto:${esc(c.email)}" style="color:var(--saffron)">${esc(c.email)}</a></td>
        <td style="max-width:180px;font-size:0.82rem;color:var(--text-muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(c.message||'—')}</td>
        <td>${shortDate(c.submitted_at)}</td>
      </tr>`).join('');
  }
  document.getElementById('consultPager').textContent =
    `Showing ${Math.min(start+1, filtered.length)}–${Math.min(start+consultPageSize, filtered.length)} of ${filtered.length} submissions`;
}

document.getElementById('consultSearch').addEventListener('input', () => { consultPage = 1; renderConsultTable(); });
document.getElementById('consultFilter').addEventListener('change', () => { consultPage = 1; allConsultations = []; loadConsultations(); });

// Export CSV
document.getElementById('exportCsvBtn').addEventListener('click', () => {
  const headers = ['Name','Age','Sex','Condition','Email','Message','Date'];
  const rows    = allConsultations.map(c => [
    c.name, c.age, c.sex, c.disease, c.email,
    (c.message||'').replace(/"/g,'""'),
    shortDate(c.submitted_at)
  ]);
  let csv = headers.join(',') + '\n' + rows.map(r => r.map(v => `"${v}"`).join(',')).join('\n');
  const blob = new Blob([csv], { type:'text/csv' });
  const a    = document.createElement('a');
  a.href     = URL.createObjectURL(blob);
  a.download = `ayusutra_consultations_${new Date().toISOString().slice(0,10)}.csv`;
  a.click();
});

// ── CONTENT MANAGER ───────────────────────────────────────────
async function loadContent() {
  try {
    const res  = await fetch('/api/admin/media', { headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` } });
    const data = await res.json();
    allContent = data.items || [];
    renderContentList();
  } catch { document.getElementById('contentList').textContent = 'Failed to load posts.'; }
}

function renderContentList() {
  const filter = document.getElementById('contentFilterType').value;
  const list   = allContent.filter(i => !filter || i.type === filter);
  const el     = document.getElementById('contentList');
  if (!list.length) {
    el.innerHTML = '<div class="t-loading" style="padding:2rem">No posts yet. Use the form above to create one.</div>';
    return;
  }
  el.innerHTML = list.map(item => `
    <div class="cl-item">
      <span class="cl-type-badge cl-t-${item.type}">${item.type}</span>
      <div class="cl-info">
        <div class="cl-title">${esc(item.title)}</div>
        <div class="cl-meta">${shortDate(item.created_at)} · ${esc(item.author || 'AyuSutra Team')}</div>
      </div>
      <button class="cl-delete-btn" data-id="${item.id}" onclick="deletePost('${item.id}')">🗑 Delete</button>
    </div>`).join('');
}

document.getElementById('contentFilterType').addEventListener('change', renderContentList);

async function deletePost(id) {
  if (!confirm('Delete this post permanently?')) return;
  try {
    const res = await fetch(`/api/admin/media/${id}`, { method: 'DELETE', headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` } });
    const d   = await res.json();
    if (d.success) {
      allContent = allContent.filter(i => i.id !== id);
      renderContentList();
    } else alert('Delete failed.');
  } catch { alert('Network error.'); }
}

// Type-specific field visibility
const typeFields = {
  testimonial: ['cf-cond-testimonial','cf-cond-testimonial2','cf-cond-testimonial3','cf-cond-testimonial4'],
  video:       ['cf-cond-video'],
  blog:        ['cf-cond-blog','cf-cond-blog2','cf-cond-blog3'],
};

function updateFormFields(type) {
  Object.values(typeFields).flat().forEach(id => {
    const el = document.getElementById(id);
    if (el) el.classList.add('hidden');
  });
  (typeFields[type] || []).forEach(id => {
    const el = document.getElementById(id);
    if (el) el.classList.remove('hidden');
  });
  // Update content textarea label
  const labels = { testimonial: 'Patient Testimonial Text', video: 'Video Description', blog: 'Article Full Content' };
  document.getElementById('cf-content-label').textContent = (labels[type] || 'Content') + ' *';
}

document.querySelectorAll('input[name="cType"]').forEach(radio => {
  radio.addEventListener('change', () => updateFormFields(radio.value));
});
updateFormFields('testimonial');

// Form submit
document.getElementById('contentForm').addEventListener('submit', async function (e) {
  e.preventDefault();
  const type   = document.querySelector('input[name="cType"]:checked')?.value || 'testimonial';
  const title   = document.getElementById('cf-title').value.trim();
  const content = document.getElementById('cf-content').value.trim();
  if (!title || !content) { document.getElementById('cfResult').textContent = 'Title and content are required.'; return; }

  const payload = {
    type, title, content,
    author:       document.getElementById('cf-author').value.trim() || 'AyuSutra Team',
    patient_name: document.getElementById('cf-patient').value.trim(),
    condition:    document.getElementById('cf-condition').value.trim(),
    location:     document.getElementById('cf-location').value.trim(),
    rating:       parseInt(document.getElementById('cf-rating').value) || 5,
    video_url:    document.getElementById('cf-video-url').value.trim(),
    category:     document.getElementById('cf-category').value.trim(),
    cover_image:  document.getElementById('cf-cover').value.trim(),
    read_time:    document.getElementById('cf-readtime').value.trim(),
  };

  if (type === 'video' && !payload.video_url) {
    document.getElementById('cfResult').textContent = 'Please enter a YouTube or Vimeo URL.';
    return;
  }

  const btn     = document.getElementById('cfSubmitBtn');
  const btnText = document.getElementById('cfBtnText');
  btn.disabled  = true;
  btnText.textContent = 'Publishing…';

  try {
    const res  = await fetch('/api/admin/media', {
      method:'POST', headers:{'Content-Type':'application/json', 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}`}, body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (data.success) {
      document.getElementById('cfResult').style.color = 'var(--green)';
      document.getElementById('cfResult').textContent = '✅ Published successfully!';
      this.reset();
      updateFormFields('testimonial');
      allContent = []; // clear cache
      loadContent();
    } else {
      document.getElementById('cfResult').style.color = 'var(--red)';
      document.getElementById('cfResult').textContent = '❌ ' + (data.detail || 'Failed to publish.');
    }
  } catch {
    document.getElementById('cfResult').style.color = 'var(--red)';
    document.getElementById('cfResult').textContent = '❌ Network error.';
  } finally {
    btn.disabled = false;
    btnText.textContent = 'Publish Post ✦';
  }
});

// ── ANALYTICS ─────────────────────────────────────────────────
async function loadAnalytics() {
  try {
    const res  = await fetch('/api/analytics?days=30', { headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` } });
    const data = await res.json();
    if (!data.success) return;
    analyticsData = data;

    document.getElementById('an-total').textContent   = data.total_visits ?? '—';
    document.getElementById('an-unique').textContent  = data.unique_users ?? '—';
    document.getElementById('an-today').textContent   = data.today_visits ?? '—';
    document.getElementById('an-consult').textContent = data.total_consultations ?? '—';

    buildDailyChart(data.daily || []);
    buildCondPieChart(data.consultations_by_disease || []);
    buildPageBarChart(data.pages?.slice(0,6) || []);
  } catch (e) { console.error('Analytics load failed:', e); }
}

// Chart.js defaults (warm AyuSutra palette)
const GOLD    = '#D4A017';
const SAFFRON = '#E8760A';
const CREAM   = '#F5EDD8';
const BROWN   = '#2A1A08';
const COLORS  = ['#D4A017','#E8760A','#F5D060','#A07820','#2D5E2E','#8B1A1A'];

Chart.defaults.font.family = "'Crimson Pro', serif";
Chart.defaults.color       = '#7A5C3A';

let _charts = {};
function destroyChart(id) { if (_charts[id]) { _charts[id].destroy(); delete _charts[id]; } }

function buildMiniVisitChart(daily) {
  destroyChart('miniVisitChart');
  const ctx = document.getElementById('miniVisitChart').getContext('2d');
  _charts['miniVisitChart'] = new Chart(ctx, {
    type: 'line',
    data: {
      labels: daily.map(d => d.date?.slice(5) || ''),
      datasets: [{
        data:           daily.map(d => d.visits),
        borderColor:    GOLD,
        backgroundColor:'rgba(212,160,23,0.12)',
        fill: true, tension: 0.4, pointRadius: 2,
      }]
    },
    options: {
      plugins: { legend: { display: false } },
      scales: { x: { display: false }, y: { display: false } },
      animation: { duration: 1000 }
    }
  });
}

function buildMiniCondChart(conditions) {
  destroyChart('miniCondChart');
  if (!conditions.length) return;
  const ctx = document.getElementById('miniCondChart').getContext('2d');
  _charts['miniCondChart'] = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels:   conditions.map(c => c.disease),
      datasets: [{ data: conditions.map(c => c.count), backgroundColor: COLORS, borderWidth: 0 }]
    },
    options: {
      plugins: { legend: { position: 'right', labels: { font: { size: 10 }, boxWidth: 10 } } },
      cutout: '65%', animation: { duration: 1000 }
    }
  });
}

function buildTopPages(pages) {
  const el  = document.getElementById('topPageslist');
  if (!pages.length) { el.textContent = 'No page data yet.'; return; }
  const max = pages[0]?.visits || 1;
  el.innerHTML = pages.map(p => `
    <div class="tp-row">
      <span class="tp-label">${p.page}</span>
      <div class="tp-bar-wrap"><div class="tp-bar" style="width:${Math.round((p.visits/max)*100)}%"></div></div>
      <span class="tp-count">${p.visits}</span>
    </div>`).join('');
}

function buildDailyChart(daily) {
  destroyChart('dailyVisitChart');
  const ctx = document.getElementById('dailyVisitChart').getContext('2d');
  _charts['dailyVisitChart'] = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: daily.map(d => d.date?.slice(5) || ''),
      datasets: [
        { label: 'Visits',        data: daily.map(d => d.visits),       backgroundColor: 'rgba(212,160,23,0.7)', borderRadius: 5 },
        { label: 'Unique Users',  data: daily.map(d => d.unique_users), backgroundColor: 'rgba(232,118,10,0.5)', borderRadius: 5 }
      ]
    },
    options: {
      plugins: { legend: { position: 'top' } },
      scales: { y: { beginAtZero: true, grid: { color: 'rgba(212,160,23,0.1)' } }, x: { grid: { display: false } } },
      animation: { duration: 1200 }
    }
  });
}

function buildCondPieChart(conditions) {
  destroyChart('condChart');
  if (!conditions.length) return;
  const ctx = document.getElementById('condChart').getContext('2d');
  _charts['condChart'] = new Chart(ctx, {
    type: 'pie',
    data: {
      labels:   conditions.map(c => c.disease),
      datasets: [{ data: conditions.map(c => c.count), backgroundColor: COLORS, borderWidth: 2, borderColor: '#FFF8EC' }]
    },
    options: {
      plugins: { legend: { position: 'bottom', labels: { font: { size: 11 }, padding: 12 } } },
      animation: { duration: 1200 }
    }
  });
}

function buildPageBarChart(pages) {
  destroyChart('pageChart');
  if (!pages.length) return;
  const ctx = document.getElementById('pageChart').getContext('2d');
  _charts['pageChart'] = new Chart(ctx, {
    type: 'bar',
    data: {
      labels:   pages.map(p => p.page),
      datasets: [{ label: 'Visits', data: pages.map(p => p.visits), backgroundColor: COLORS, borderRadius: 6 }]
    },
    options: {
      indexAxis: 'y',
      plugins: { legend: { display: false } },
      scales: { x: { beginAtZero: true, grid: { color: 'rgba(212,160,23,0.1)' } }, y: { grid: { display: false } } },
      animation: { duration: 1000 }
    }
  });
}

// window.switchSection exposed for inline onclick in HTML
window.switchSection    = switchSection;
window.deletePost       = deletePost;
window.deleteDoctor     = deleteDoctor;
window.editDoctor       = editDoctor;
window.closeEditModal   = closeEditModal;
window.submitEditDoctor = submitEditDoctor;
window.deleteProgram    = deleteProgram;

// ── DOCTOR MANAGEMENT ─────────────────────────────────────────
let doctorDataCache = [];

async function loadDoctors() {
  try {
    const res = await fetch('/api/admin/doctors', { headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` } });
    const data = await res.json();
    allDoctors = data.doctors || [];
    renderDoctorList();
  } catch { document.getElementById('doctorList').textContent = 'Failed to load doctors.'; }
}

function renderDoctorList() {
  const el = document.getElementById('doctorList');
  const countEl = document.getElementById('doctorCount');
  if (countEl) countEl.textContent = `${allDoctors.length} / 10 slots`;
  if (!allDoctors.length) {
    el.innerHTML = '<div class="t-loading" style="padding:2rem">No doctors added yet. Use the form above to add one.</div>';
    return;
  }
  el.innerHTML = allDoctors.map(doc => `
    <div class="dl-item">
      <div class="dl-photo">
        ${doc.photo_url ? `<img src="${esc(doc.photo_url)}" alt="${esc(doc.name)}"/>` : `<span class="dl-photo-placeholder">🩺</span>`}
      </div>
      <div class="dl-info">
        <div class="dl-name">${esc(doc.name)}</div>
        <div class="dl-spec">${esc(doc.specialization)}</div>
        <div class="dl-summary">${esc(doc.work_summary).slice(0, 120)}${doc.work_summary.length > 120 ? '…' : ''}</div>
        <div class="dl-date">${shortDate(doc.created_at)}</div>
      </div>
      <div style="display:flex;flex-direction:column;gap:0.5rem;">
        <button class="a-btn-sm" style="background:linear-gradient(135deg,#2D7D2D,#3EA83E)" onclick="editDoctor('${doc.id}')">✏️ Edit</button>
        <button class="cl-delete-btn" onclick="deleteDoctor('${doc.id}')">🗑 Delete</button>
      </div>
    </div>`).join('');
}

// Photo preview
const dfPhoto = document.getElementById('df-photo');
if (dfPhoto) {
  dfPhoto.addEventListener('change', function () {
    const preview = document.getElementById('df-photo-preview');
    if (this.files && this.files[0]) {
      const reader = new FileReader();
      reader.onload = e => {
        preview.innerHTML = `<img src="${e.target.result}" alt="Preview" style="max-width:120px;max-height:120px;border-radius:12px;border:2px solid var(--gold);margin-top:0.5rem;"/>`;
      };
      reader.readAsDataURL(this.files[0]);
    } else {
      preview.innerHTML = '';
    }
  });
}

// Doctor form submit (multipart/form-data)
const doctorForm = document.getElementById('doctorForm');
if (doctorForm) {
  doctorForm.addEventListener('submit', async function (e) {
    e.preventDefault();
    const name = document.getElementById('df-name').value.trim();
    const spec = document.getElementById('df-spec').value.trim();
    const summary = document.getElementById('df-summary').value.trim();
    if (!name || !spec || !summary) {
      document.getElementById('dfResult').textContent = 'Name, specialization and summary are required.';
      return;
    }

    const formData = new FormData();
    formData.append('name', name);
    formData.append('specialization', spec);
    formData.append('work_summary', summary);
    const photoFile = document.getElementById('df-photo').files[0];
    if (photoFile) formData.append('photo', photoFile);

    const btn = document.getElementById('dfSubmitBtn');
    const btnText = document.getElementById('dfBtnText');
    btn.disabled = true;
    btnText.textContent = 'Adding…';

    try {
      const res = await fetch('/api/admin/doctors', {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` },
        body: formData
      });
      const data = await res.json();
      if (data.success) {
        document.getElementById('dfResult').style.color = 'var(--green)';
        document.getElementById('dfResult').textContent = '✅ Doctor added successfully!';
        this.reset();
        document.getElementById('df-photo-preview').innerHTML = '';
        allDoctors = [];
        loadDoctors();
      } else {
        document.getElementById('dfResult').style.color = 'var(--red-indian)';
        document.getElementById('dfResult').textContent = '❌ ' + (data.detail || 'Failed to add doctor.');
      }
    } catch {
      document.getElementById('dfResult').style.color = 'var(--red-indian)';
      document.getElementById('dfResult').textContent = '❌ Network error.';
    } finally {
      btn.disabled = false;
      btnText.textContent = 'Add Doctor ✦';
    }
  });
}

async function deleteDoctor(id) {
  if (!confirm('Delete this doctor profile permanently?')) return;
  try {
    const res = await fetch(`/api/admin/doctors/${id}`, {
      method: 'DELETE',
      headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` }
    });
    const d = await res.json();
    if (d.success) {
      allDoctors = allDoctors.filter(i => i.id !== id);
      renderDoctorList();
    } else alert('Delete failed.');
  } catch { alert('Network error.'); }
}

// ── DOCTOR EDIT MODAL ─────────────────────────────────────────
function editDoctor(id) {
  const doc = allDoctors.find(d => d.id === id);
  if (!doc) return;
  document.getElementById('editDoctorId').value    = id;
  document.getElementById('edit-spec').value       = doc.specialization || '';
  document.getElementById('edit-summary').value    = doc.work_summary   || '';
  document.getElementById('editDoctorResult').textContent = '';
  document.getElementById('edit-photo-preview').innerHTML = '';
  document.getElementById('edit-photo').value = '';
  const modal = document.getElementById('editDoctorModal');
  modal.style.display = 'flex';
}

function closeEditModal() {
  document.getElementById('editDoctorModal').style.display = 'none';
}

document.getElementById('edit-photo')?.addEventListener('change', function () {
  const preview = document.getElementById('edit-photo-preview');
  if (this.files && this.files[0]) {
    const reader = new FileReader();
    reader.onload = e => {
      preview.innerHTML = `<img src="${e.target.result}" alt="Preview" style="max-width:120px;max-height:120px;border-radius:12px;border:2px solid var(--gold);margin-top:0.5rem;"/>`;
    };
    reader.readAsDataURL(this.files[0]);
  } else {
    preview.innerHTML = '';
  }
});

async function submitEditDoctor() {
  const id      = document.getElementById('editDoctorId').value;
  const spec    = document.getElementById('edit-spec').value.trim();
  const summary = document.getElementById('edit-summary').value.trim();
  const resultEl= document.getElementById('editDoctorResult');
  const btn     = document.getElementById('editDoctorSubmit');

  if (!spec || !summary) {
    resultEl.style.color = 'var(--red-indian)';
    resultEl.textContent = 'Specialization and about fields are required.';
    return;
  }

  const formData = new FormData();
  formData.append('specialization', spec);
  formData.append('work_summary', summary);
  const photoFile = document.getElementById('edit-photo').files[0];
  if (photoFile) formData.append('photo', photoFile);

  btn.disabled = true;
  btn.textContent = 'Saving…';

  try {
    const res = await fetch(`/api/admin/doctors/${id}`, {
      method: 'PATCH',
      headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` },
      body: formData
    });
    const data = await res.json();
    if (data.success) {
      resultEl.style.color = 'var(--green)';
      resultEl.textContent = '✅ Doctor updated successfully!';
      allDoctors = []; // clear cache
      loadDoctors();
      setTimeout(() => closeEditModal(), 1200);
    } else {
      resultEl.style.color = 'var(--red-indian)';
      resultEl.textContent = '❌ ' + (data.detail || 'Update failed.');
    }
  } catch {
    resultEl.style.color = 'var(--red-indian)';
    resultEl.textContent = '❌ Network error.';
  } finally {
    btn.disabled = false;
    btn.textContent = 'Save Changes ✦';
  }
}

// ── PROGRAM MANAGEMENT ────────────────────────────────────────
async function loadPrograms() {
  try {
    const res = await fetch('/api/admin/programs', { headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` } });
    const data = await res.json();
    allPrograms = data.programs || [];
    renderProgramList();
  } catch { document.getElementById('programList').textContent = 'Failed to load programs.'; }
}

function renderProgramList() {
  const el = document.getElementById('programList');
  const countEl = document.getElementById('programCount');
  if (countEl) countEl.textContent = `${allPrograms.length} / 10 slots`;
  if (!allPrograms.length) {
    el.innerHTML = '<div class="t-loading" style="padding:2rem">No programs published yet. Use the form above to create one.</div>';
    return;
  }
  el.innerHTML = allPrograms.map(prog => `
    <div class="pl-item">
      <div class="pl-info">
        <div class="pl-title">${esc(prog.title)}</div>
        <div class="pl-desc">${esc(prog.description).slice(0, 150)}${prog.description.length > 150 ? '…' : ''}</div>
        <div class="pl-meta">
          ${prog.date ? `<span>📅 ${esc(prog.date)}</span>` : ''}
          ${prog.time ? `<span>🕐 ${esc(prog.time)}</span>` : ''}
          ${prog.location ? `<span>📍 ${esc(prog.location)}</span>` : ''}
        </div>
        <div class="dl-date">${shortDate(prog.created_at)}</div>
      </div>
      <button class="cl-delete-btn" onclick="deleteProgram('${prog.id}')">🗑 Delete</button>
    </div>`).join('');
}

// Program form submit
const programForm = document.getElementById('programForm');
if (programForm) {
  programForm.addEventListener('submit', async function (e) {
    e.preventDefault();
    const title = document.getElementById('pf-title').value.trim();
    const desc = document.getElementById('pf-desc').value.trim();
    if (!title || !desc) {
      document.getElementById('pfResult').textContent = 'Title and description are required.';
      return;
    }
    const payload = {
      title, description: desc,
      date: document.getElementById('pf-date').value || '',
      time: document.getElementById('pf-time').value.trim() || '',
      location: document.getElementById('pf-location').value.trim() || '',
      image_url: document.getElementById('pf-image').value.trim() || '',
      registration_link: document.getElementById('pf-reglink').value.trim() || '',
    };
    const btn = document.getElementById('pfSubmitBtn');
    const btnText = document.getElementById('pfBtnText');
    btn.disabled = true; btnText.textContent = 'Publishing\u2026';
    try {
      const res = await fetch('/api/admin/programs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (data.success) {
        document.getElementById('pfResult').style.color = 'var(--green)';
        document.getElementById('pfResult').textContent = '\u2705 Program published successfully!';
        this.reset(); allPrograms = []; loadPrograms();
      } else {
        document.getElementById('pfResult').style.color = 'var(--red-indian)';
        document.getElementById('pfResult').textContent = '\u274c ' + (data.detail || 'Failed to publish.');
      }
    } catch {
      document.getElementById('pfResult').style.color = 'var(--red-indian)';
      document.getElementById('pfResult').textContent = '\u274c Network error.';
    } finally {
      btn.disabled = false; btnText.textContent = 'Publish Program \u2726';
    }
  });
}

async function deleteProgram(id) {
  if (!confirm('Delete this program permanently?')) return;
  try {
    const res = await fetch(`/api/admin/programs/${id}`, {
      method: 'DELETE',
      headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` }
    });
    const d = await res.json();
    if (d.success) { allPrograms = allPrograms.filter(i => i.id !== id); renderProgramList(); }
    else alert('Delete failed.');
  } catch { alert('Network error.'); }
}

// \u2500\u2500 ASSESSMENT LEADS \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
let allLeads = [];
let leadsPage = 1, leadsPageSize = 50;

async function loadLeads() {
  try {
    const res = await fetch('/api/admin/assessment-results', {
      headers: { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` }
    });
    const data = await res.json();
    allLeads = data.leads || [];
    renderLeadsTable();
    const kpiEl = document.getElementById('kpi-leads');
    if (kpiEl) kpiEl.textContent = allLeads.length;
    const searchEl = document.getElementById('leadsSearch');
    if (searchEl && !searchEl._wired) {
      searchEl._wired = true;
      searchEl.addEventListener('input', () => { leadsPage = 1; renderLeadsTable(); });
    }
    const filterEl = document.getElementById('leadsAssessFilter');
    if (filterEl && !filterEl._wired) {
      filterEl._wired = true;
      filterEl.addEventListener('change', () => { leadsPage = 1; renderLeadsTable(); });
    }
    const csvBtn = document.getElementById('exportLeadsCsvBtn');
    if (csvBtn && !csvBtn._wired) { csvBtn._wired = true; csvBtn.addEventListener('click', exportLeadsCsv); }
    const xlBtn  = document.getElementById('exportLeadsExcelBtn');
    if (xlBtn  && !xlBtn._wired)  { xlBtn._wired  = true; xlBtn.addEventListener('click', exportLeadsExcel); }
    const pdfBtn = document.getElementById('exportLeadsPdfBtn');
    if (pdfBtn && !pdfBtn._wired) { pdfBtn._wired = true; pdfBtn.addEventListener('click', exportLeadsPdf); }
  } catch {
    const el = document.getElementById('leadsBody');
    if (el) el.innerHTML = '<tr><td colspan="7" class="t-loading">Failed to load assessment data.</td></tr>';
  }
}

function renderLeadsTable() {
  const q  = (document.getElementById('leadsSearch')?.value       || '').toLowerCase();
  const af = (document.getElementById('leadsAssessFilter')?.value  || '').toLowerCase();
  const filtered = allLeads.filter(l =>
    (!q  || (l.contact||'').toLowerCase().includes(q) ||
             (l.assessment||'').toLowerCase().includes(q) ||
             (l.result_summary||'').toLowerCase().includes(q)) &&
    (!af || (l.assessment||'').toLowerCase().includes(af))
  );
  const start = (leadsPage - 1) * leadsPageSize;
  const page  = filtered.slice(start, start + leadsPageSize);
  const tbody = document.getElementById('leadsBody');
  if (!tbody) return;
  if (!page.length) {
    tbody.innerHTML = '<tr><td colspan="7" class="t-loading">No assessment records found.</td></tr>';
  } else {
    const rc = r => !r ? '#7A5C3A' : r.toLowerCase().includes('high') ? '#C0392B' : r.toLowerCase().includes('mod') ? '#D4A017' : '#2D7D2D';
    tbody.innerHTML = page.map((l, i) => `
      <tr>
        <td>${start + i + 1}</td>
        <td><code style="font-size:0.82rem;color:var(--saffron)">${esc(l.contact)}</code></td>
        <td><span class="status-badge" style="background:rgba(212,160,23,0.1);color:var(--gold-deep);border:1px solid rgba(212,160,23,0.25)">${esc(l.assessment)}</span></td>
        <td><strong>${esc(l.score || '\u2014')}</strong></td>
        <td>${l.risk_level
          ? `<span class="status-badge" style="background:${rc(l.risk_level)}22;color:${rc(l.risk_level)};border:1px solid ${rc(l.risk_level)}44;font-size:0.78rem">${esc(l.risk_level.toUpperCase())}</span>`
          : '\u2014'
        }</td>
        <td style="max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:0.82rem;color:var(--text-muted)" title="${esc(l.result_summary||'')}">${esc(l.result_summary || '\u2014')}</td>
        <td>${shortDate(l.submitted_at)}</td>
      </tr>`).join('');
  }
  const pEl = document.getElementById('leadsPager');
  if (pEl) pEl.textContent = filtered.length
    ? `Showing ${start + 1}\u2013${Math.min(start + leadsPageSize, filtered.length)} of ${filtered.length} records`
    : '';
}

// \u2500\u2500 EXPORT: CSV \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
function exportLeadsCsv() {
  const h = ['Contact','Assessment','Score','Risk Level','Result Summary','Date'];
  const r = allLeads.map(l => [
    l.contact, l.assessment, l.score||'', l.risk_level||'',
    (l.result_summary||'').replace(/"/g,'""'), shortDate(l.submitted_at)
  ]);
  const csv = [h,...r].map(row => row.map(v => `"${v}"`).join(',')).join('\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
  a.download = `ayusutra_assessments_${new Date().toISOString().slice(0,10)}.csv`;
  a.click();
}

// \u2500\u2500 EXPORT: Excel \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
function exportLeadsExcel() {
  const doIt = () => {
    const rows = allLeads.map(l => ({
      'Contact': l.contact||'', 'Assessment': l.assessment||'',
      'Score': l.score||'', 'Risk Level': l.risk_level||'',
      'Result Summary': l.result_summary||'', 'Date': shortDate(l.submitted_at)
    }));
    const ws = XLSX.utils.json_to_sheet(rows);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Assessment Results');
    XLSX.writeFile(wb, `ayusutra_assessments_${new Date().toISOString().slice(0,10)}.xlsx`);
  };
  if (typeof XLSX !== 'undefined') { doIt(); return; }
  const s = document.createElement('script');
  s.src = 'https://cdnjs.cloudflare.com/ajax/libs/xlsx/0.18.5/xlsx.full.min.js';
  s.onload = doIt;
  document.head.appendChild(s);
}

// \u2500\u2500 EXPORT: PDF \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
function exportLeadsPdf() {
  const load = url => new Promise(res => {
    const s = document.createElement('script'); s.src = url; s.onload = res;
    document.head.appendChild(s);
  });
  (async () => {
    if (!window.jspdf) await load('https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js');
    if (!window.jspdf?.jsPDF?.prototype?.autoTable) {
      await load('https://cdnjs.cloudflare.com/ajax/libs/jspdf-autotable/3.8.2/jspdf.plugin.autotable.min.js');
    }
    const { jsPDF } = window.jspdf;
    const doc = new jsPDF({ orientation: 'landscape' });
    doc.setFont('helvetica','bold'); doc.setFontSize(16);
    doc.text('AyuSutra \u2014 Assessment Results', 14, 15);
    doc.setFont('helvetica','normal'); doc.setFontSize(10);
    doc.text(`Generated: ${new Date().toLocaleDateString('en-IN')} | Total: ${allLeads.length} records`, 14, 22);
    doc.autoTable({
      head: [['Contact','Assessment','Score','Risk','Result Summary','Date']],
      body: allLeads.map(l => [
        l.contact, l.assessment, l.score||'\u2014', l.risk_level||'\u2014',
        (l.result_summary||'\u2014').slice(0,50), shortDate(l.submitted_at)
      ]),
      startY: 28,
      styles: { fontSize: 8, cellPadding: 2 },
      headStyles: { fillColor: [212,160,23], textColor: [42,26,8], fontStyle: 'bold' },
      alternateRowStyles: { fillColor: [255,248,236] },
    });
    doc.save(`ayusutra_assessments_${new Date().toISOString().slice(0,10)}.pdf`);
  })().catch(e => { console.error(e); alert('PDF export failed.'); });
}
