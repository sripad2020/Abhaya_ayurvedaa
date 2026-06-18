import re

path = r'c:\Users\sripa\OneDrive\Desktop\final_version\static\js\admin.js'
src = open(path, 'r', encoding='utf-8').read()

# Cut everything from the ASSESSMENT LEADS comment onwards
cut_marker = '// \u2500\u2500 ASSESSMENT LEADS'
cut_idx = src.find(cut_marker)
if cut_idx == -1:
    print("ERROR: cut marker not found"); exit(1)

top = src[:cut_idx]
print(f"Keeping top {cut_idx} chars. Appending new leads analytics section...")

new_leads = r"""// ── LEAD ANALYTICS DASHBOARD ───────────────────────────────────
let allLeads      = [];
let leadsPage     = 1;
let leadsPageSize = 50;
let _leadsCharts  = {};

function _destroyLeadChart(id) {
  if (_leadsCharts[id]) { _leadsCharts[id].destroy(); delete _leadsCharts[id]; }
}

async function loadLeads() {
  try {
    const headers = { 'Authorization': `Bearer ${sessionStorage.getItem('ayuAdminToken')}` };

    // Fetch analytics + full list in parallel
    const [analyticsRes, listRes] = await Promise.all([
      fetch('/api/admin/leads-analytics', { headers }),
      fetch('/api/admin/assessment-results', { headers }),
    ]);

    const analytics = await analyticsRes.json();
    const listData  = await listRes.json();

    allLeads = listData.leads || [];

    if (analytics.success) {
      _renderLeadsKpis(analytics);
      _buildLeadsTrendChart(analytics.daily_trend || []);
      _buildLeadsAssessChart(analytics.by_assessment || []);
      _buildLeadsRiskChart(analytics.by_risk || []);
      _renderHighRiskTable(analytics.high_risk || []);
    }

    renderLeadsTable();

    // Update overview KPI
    const kpiEl = document.getElementById('kpi-leads');
    if (kpiEl) kpiEl.textContent = allLeads.length;

    // Wire controls
    _wireLeadsControls();

  } catch (e) {
    console.error('Lead analytics load failed:', e);
    const el = document.getElementById('leadsBody');
    if (el) el.innerHTML = '<tr><td colspan="8" class="t-loading">Failed to load data.</td></tr>';
  }
}

// ── KPIs ────────────────────────────────────────────────────
function _renderLeadsKpis(an) {
  const s = id => document.getElementById(id);
  if (s('la-total'))    s('la-total').textContent    = an.total          ?? '—';
  if (s('la-unique'))   s('la-unique').textContent   = an.unique_contacts ?? '—';
  if (s('la-highrisk')) s('la-highrisk').textContent = (an.high_risk || []).length;
  // Today's leads = last item of daily_trend
  const today = (an.daily_trend || []).at(-1);
  if (s('la-today')) s('la-today').textContent = today?.count ?? '0';
}

// ── TREND CHART ─────────────────────────────────────────────
function _buildLeadsTrendChart(trend) {
  _destroyLeadChart('leadsTrendChart');
  const canvas = document.getElementById('leadsTrendChart');
  if (!canvas) return;
  _leadsCharts['leadsTrendChart'] = new Chart(canvas.getContext('2d'), {
    type: 'line',
    data: {
      labels:   trend.map(d => d.date?.slice(5) || ''),
      datasets: [{
        label: 'Daily Leads',
        data:  trend.map(d => d.count),
        borderColor: '#D4A017',
        backgroundColor: 'rgba(212,160,23,0.12)',
        fill: true, tension: 0.4, pointRadius: 3,
        pointBackgroundColor: '#D4A017',
      }]
    },
    options: {
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 10 } },
        y: { beginAtZero: true, grid: { color: 'rgba(212,160,23,0.08)' } }
      },
      animation: { duration: 900 }
    }
  });
}

// ── ASSESSMENT BREAKDOWN CHART ───────────────────────────────
function _buildLeadsAssessChart(data) {
  _destroyLeadChart('leadsAssessChart');
  const canvas = document.getElementById('leadsAssessChart');
  if (!canvas || !data.length) return;
  const COLORS = ['#D4A017','#E8760A','#F5D060','#A07820','#2D5E2E','#8B1A1A','#5B4A2E','#C0392B','#D4A017','#F39C12'];
  _leadsCharts['leadsAssessChart'] = new Chart(canvas.getContext('2d'), {
    type: 'bar',
    data: {
      labels:   data.map(d => d.name.length > 18 ? d.name.slice(0,16)+'…' : d.name),
      datasets: [{
        label: 'Leads',
        data:  data.map(d => d.count),
        backgroundColor: data.map((_, i) => COLORS[i % COLORS.length] + 'CC'),
        borderRadius: 6,
      }]
    },
    options: {
      indexAxis: 'y',
      plugins: { legend: { display: false } },
      scales: {
        x: { beginAtZero: true, grid: { color: 'rgba(212,160,23,0.08)' } },
        y: { grid: { display: false }, ticks: { font: { size: 10 } } }
      },
      animation: { duration: 900 }
    }
  });
}

// ── RISK CHART ───────────────────────────────────────────────
function _buildLeadsRiskChart(data) {
  _destroyLeadChart('leadsRiskChart');
  const canvas = document.getElementById('leadsRiskChart');
  if (!canvas || !data.length) return;
  const riskColors = { 'High': '#C0392B', 'Moderate': '#E67E22', 'Low': '#2D7D2D', 'Unknown': '#95A5A6' };
  _leadsCharts['leadsRiskChart'] = new Chart(canvas.getContext('2d'), {
    type: 'doughnut',
    data: {
      labels:   data.map(d => d.level),
      datasets: [{
        data: data.map(d => d.count),
        backgroundColor: data.map(d => riskColors[d.level] || '#95A5A6'),
        borderWidth: 3,
        borderColor: '#FFF8EC',
      }]
    },
    options: {
      cutout: '60%',
      plugins: { legend: { position: 'bottom', labels: { padding: 14, font: { size: 11 } } } },
      animation: { duration: 900 }
    }
  });
}

// ── HIGH RISK TABLE ──────────────────────────────────────────
function _renderHighRiskTable(items) {
  const tbody = document.getElementById('highRiskBody');
  const countEl = document.getElementById('hrCount');
  if (!tbody) return;
  if (countEl) countEl.textContent = `${items.length} contact${items.length !== 1 ? 's' : ''} need follow-up`;
  if (!items.length) {
    tbody.innerHTML = '<tr><td colspan="7" class="t-loading" style="color:#2D7D2D">No high-risk contacts yet — great news!</td></tr>';
    return;
  }
  const rc = r => !r ? '#7A5C3A' : r.toLowerCase().includes('high') ? '#C0392B' : '#E67E22';
  tbody.innerHTML = items.map((l, i) => {
    const isEmail = l.contact?.includes('@');
    const actionHtml = isEmail
      ? `<a href="mailto:${esc(l.contact)}?subject=AyuSutra%20Follow-Up&body=Dear%20Patient%2C%0A%0AThank%20you%20for%20completing%20the%20${esc(l.assessment)}%20assessment." class="a-btn-sm" style="font-size:0.75rem;padding:0.3rem 0.8rem">✉ Email</a>`
      : `<a href="tel:${esc(l.contact)}" class="a-btn-sm" style="font-size:0.75rem;padding:0.3rem 0.8rem">📞 Call</a>`;
    return `
      <tr style="background:rgba(192,57,43,0.04)">
        <td>${i + 1}</td>
        <td><strong style="color:var(--saffron);letter-spacing:0.02em">${esc(l.contact)}</strong></td>
        <td><span class="status-badge" style="background:rgba(212,160,23,0.1);color:var(--gold-deep);border:1px solid rgba(212,160,23,0.25);font-size:0.78rem">${esc(l.assessment)}</span></td>
        <td><strong>${esc(l.score || '—')}</strong></td>
        <td><span class="status-badge" style="background:${rc(l.risk_level)}22;color:${rc(l.risk_level)};border:1px solid ${rc(l.risk_level)}44;font-size:0.78rem">${esc((l.risk_level||'').toUpperCase())}</span></td>
        <td>${shortDate(l.submitted_at)}</td>
        <td>${actionHtml}</td>
      </tr>`;
  }).join('');
}

// ── WIRE ALL CONTROLS ────────────────────────────────────────
function _wireLeadsControls() {
  const wire = (id, ev, fn) => {
    const el = document.getElementById(id);
    if (el && !el._wired) { el._wired = true; el.addEventListener(ev, fn); }
  };
  wire('leadsSearch',      'input',  () => { leadsPage = 1; renderLeadsTable(); });
  wire('leadsAssessFilter','change', () => { leadsPage = 1; renderLeadsTable(); });
  wire('leadsRiskFilter',  'change', () => { leadsPage = 1; renderLeadsTable(); });
  wire('exportLeadsCsvBtn',  'click', exportLeadsCsv);
  wire('exportLeadsExcelBtn','click', exportLeadsExcel);
  wire('exportLeadsPdfBtn',  'click', exportLeadsPdf);
}

// ── MAIN TABLE RENDER ────────────────────────────────────────
function renderLeadsTable() {
  const q  = (document.getElementById('leadsSearch')?.value       || '').toLowerCase();
  const af = (document.getElementById('leadsAssessFilter')?.value  || '').toLowerCase();
  const rf = (document.getElementById('leadsRiskFilter')?.value    || '').toLowerCase();

  const filtered = allLeads.filter(l =>
    (!q  || (l.contact||'').toLowerCase().includes(q) ||
             (l.assessment||'').toLowerCase().includes(q) ||
             (l.result_summary||'').toLowerCase().includes(q)) &&
    (!af || (l.assessment||'').toLowerCase().includes(af)) &&
    (!rf || (l.risk_level||'').toLowerCase().includes(rf))
  );

  const start = (leadsPage - 1) * leadsPageSize;
  const page  = filtered.slice(start, start + leadsPageSize);
  const tbody = document.getElementById('leadsBody');
  if (!tbody) return;

  if (!page.length) {
    tbody.innerHTML = '<tr><td colspan="8" class="t-loading">No records match your filters.</td></tr>';
  } else {
    const rc = r => !r ? '#7A5C3A' : r.toLowerCase().includes('high') ? '#C0392B' : r.toLowerCase().includes('mod') ? '#E67E22' : '#2D7D2D';
    tbody.innerHTML = page.map((l, i) => {
      const isEmail = l.contact?.includes('@');
      const followUp = isEmail
        ? `<a href="mailto:${esc(l.contact)}?subject=AyuSutra%20Health%20Follow-Up" style="color:var(--saffron);font-size:0.8rem;text-decoration:none">✉ Email</a>`
        : `<a href="tel:${esc(l.contact)}" style="color:var(--saffron);font-size:0.8rem;text-decoration:none">📞 Call</a>`;
      return `
        <tr>
          <td>${start + i + 1}</td>
          <td>
            <div style="font-weight:700;color:var(--brown-dark);font-size:0.88rem">${esc(l.contact)}</div>
            <div style="font-size:0.75rem;color:var(--text-muted)">${isEmail ? '📧 Email' : '📱 Phone'}</div>
          </td>
          <td><span class="status-badge" style="background:rgba(212,160,23,0.1);color:var(--gold-deep);border:1px solid rgba(212,160,23,0.25)">${esc(l.assessment)}</span></td>
          <td><strong>${esc(l.score || '—')}</strong></td>
          <td>${l.risk_level
            ? `<span class="status-badge" style="background:${rc(l.risk_level)}22;color:${rc(l.risk_level)};border:1px solid ${rc(l.risk_level)}44;font-size:0.78rem">${esc(l.risk_level.toUpperCase())}</span>`
            : '—'
          }</td>
          <td style="max-width:190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:0.82rem;color:var(--text-muted)" title="${esc(l.result_summary||'')}">${esc(l.result_summary||'—')}</td>
          <td style="font-size:0.82rem">${fmtDate(l.submitted_at)}</td>
          <td>${followUp}</td>
        </tr>`;
    }).join('');
  }

  const pEl = document.getElementById('leadsPager');
  if (pEl) pEl.textContent = filtered.length
    ? `Showing ${start+1}–${Math.min(start+leadsPageSize, filtered.length)} of ${filtered.length} records`
    : '';
}

// ── EXPORT: CSV ──────────────────────────────────────────────
function exportLeadsCsv() {
  const h = ['Contact','Type','Assessment','Score','Risk Level','Result Summary','Date'];
  const r = allLeads.map(l => [
    l.contact, l.contact?.includes('@') ? 'Email' : 'Phone',
    l.assessment, l.score||'', l.risk_level||'',
    (l.result_summary||'').replace(/"/g,'""'), fmtDate(l.submitted_at)
  ]);
  const csv = [h,...r].map(row => row.map(v => `"${v}"`).join(',')).join('\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv],{type:'text/csv'}));
  a.download = `ayusutra_leads_${new Date().toISOString().slice(0,10)}.csv`;
  a.click();
}

// ── EXPORT: Excel ────────────────────────────────────────────
function exportLeadsExcel() {
  const doIt = () => {
    const rows = allLeads.map(l => ({
      'Contact':        l.contact||'',
      'Contact Type':   l.contact?.includes('@') ? 'Email' : 'Phone',
      'Assessment':     l.assessment||'',
      'Score':          l.score||'',
      'Risk Level':     l.risk_level||'',
      'Result Summary': l.result_summary||'',
      'Date':           fmtDate(l.submitted_at),
    }));
    const ws = XLSX.utils.json_to_sheet(rows);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Assessment Leads');
    XLSX.writeFile(wb, `ayusutra_leads_${new Date().toISOString().slice(0,10)}.xlsx`);
  };
  if (typeof XLSX !== 'undefined') { doIt(); return; }
  const s = document.createElement('script');
  s.src = 'https://cdnjs.cloudflare.com/ajax/libs/xlsx/0.18.5/xlsx.full.min.js';
  s.onload = doIt; document.head.appendChild(s);
}

// ── EXPORT: PDF ──────────────────────────────────────────────
function exportLeadsPdf() {
  const load = url => new Promise(res => {
    const s = document.createElement('script'); s.src = url; s.onload = res; document.head.appendChild(s);
  });
  (async () => {
    if (!window.jspdf) await load('https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js');
    if (!window.jspdf?.jsPDF?.prototype?.autoTable)
      await load('https://cdnjs.cloudflare.com/ajax/libs/jspdf-autotable/3.8.2/jspdf.plugin.autotable.min.js');
    const { jsPDF } = window.jspdf;
    const doc = new jsPDF({ orientation: 'landscape' });
    doc.setFont('helvetica','bold'); doc.setFontSize(16);
    doc.text('AyuSutra \u2014 Assessment Leads Report', 14, 15);
    doc.setFont('helvetica','normal'); doc.setFontSize(10);
    doc.text(`Generated: ${new Date().toLocaleDateString('en-IN')} | Total Records: ${allLeads.length}`, 14, 22);
    doc.autoTable({
      head: [['Contact','Type','Assessment','Score','Risk','Summary','Date']],
      body: allLeads.map(l => [
        l.contact, l.contact?.includes('@') ? 'Email' : 'Phone',
        l.assessment, l.score||'\u2014', l.risk_level||'\u2014',
        (l.result_summary||'\u2014').slice(0,40), shortDate(l.submitted_at)
      ]),
      startY: 28,
      styles: { fontSize: 7, cellPadding: 2 },
      headStyles: { fillColor: [212,160,23], textColor: [42,26,8], fontStyle: 'bold' },
      alternateRowStyles: { fillColor: [255,248,236] },
      columnStyles: { 0: { fontStyle: 'bold' } }
    });
    doc.save(`ayusutra_leads_${new Date().toISOString().slice(0,10)}.pdf`);
  })().catch(e => { console.error(e); alert('PDF export failed.'); });
}
"""

final = top + new_leads
open(path, 'w', encoding='utf-8').write(final)
lines = final.count('\n')
print(f"SUCCESS: admin.js written ({len(final)} chars, ~{lines} lines)")

# Verify
checks = [
    ('loadLeads', 'loadLeads function'),
    ('_renderLeadsKpis', 'KPI renderer'),
    ('_buildLeadsTrendChart', 'trend chart'),
    ('_buildLeadsAssessChart', 'assessment chart'),
    ('_buildLeadsRiskChart', 'risk chart'),
    ('_renderHighRiskTable', 'high risk table'),
    ('renderLeadsTable', 'full leads table'),
    ('leadsRiskFilter', 'risk filter'),
    ('exportLeadsCsv', 'CSV export'),
    ('exportLeadsExcel', 'Excel export'),
    ('exportLeadsPdf', 'PDF export'),
    ('Follow-Up', 'follow-up links'),
    ('/api/admin/leads-analytics', 'analytics endpoint call'),
]
all_ok = True
for token, label in checks:
    found = token in final
    if not found: all_ok = False
    print(f"  [{'OK' if found else 'MISSING'}] {label}")
print("\nadmin.js:", "ALL CHECKS PASSED" if all_ok else "ISSUES FOUND")
