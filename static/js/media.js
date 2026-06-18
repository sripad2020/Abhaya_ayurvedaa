/* ============================================================
   AyuSutra — media.js
   Tab switching + dynamic content loading from /api/media
   ============================================================ */

// ── Cache ──────────────────────────────────────────────────────
const cache = {};

// ── Tab switching ──────────────────────────────────────────────
document.querySelectorAll('.m-tab').forEach(tab => {
  tab.addEventListener('click', function () {
    const type = this.dataset.tab;
    document.querySelectorAll('.m-tab').forEach(t => {
      t.classList.remove('active');
      t.setAttribute('aria-selected', 'false');
    });
    document.querySelectorAll('.m-panel').forEach(p => p.classList.remove('active'));
    this.classList.add('active');
    this.setAttribute('aria-selected', 'true');
    document.getElementById(`panel-${type}`).classList.add('active');
    loadContent(type);
  });
});

// ── YouTube / Vimeo URL → Embed URL ────────────────────────────
function toEmbedUrl(url) {
  if (!url) return '';
  // YouTube
  const ytMatch = url.match(/(?:youtube\.com\/watch\?v=|youtu\.be\/)([A-Za-z0-9_-]{11})/);
  if (ytMatch) return `https://www.youtube.com/embed/${ytMatch[1]}?rel=0&modestbranding=1`;
  // Vimeo
  const vmMatch = url.match(/vimeo\.com\/(\d+)/);
  if (vmMatch) return `https://player.vimeo.com/video/${vmMatch[1]}?dnt=1`;
  // Already an embed URL
  if (url.includes('embed')) return url;
  return '';
}

// ── Star rating HTML ───────────────────────────────────────────
function stars(n) {
  return '★'.repeat(Math.min(5, Math.max(1, n))) + '☆'.repeat(5 - Math.min(5, Math.max(1, n)));
}

// ── Format date ────────────────────────────────────────────────
function fmtDate(iso) {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
  } catch { return iso.slice(0, 10); }
}

// ── Initials from name ─────────────────────────────────────────
function initials(name) {
  return (name || 'A')
    .split(' ')
    .map(w => w[0] || '')
    .join('')
    .toUpperCase()
    .slice(0, 2);
}

// ── TESTIMONIAL CARD HTML ──────────────────────────────────────
function renderTestimonial(item, delay) {
  const name  = item.patient_name || item.author || 'AyuSutra Patient';
  const loc   = item.location ? `${item.location}` : '';
  const cond  = item.condition ? `<span class="tcard-condition">${item.condition}</span>` : '';
  return `
    <article class="tcard" style="animation-delay:${delay}s">
      <span class="tcard-quote-mark">"</span>
      <div class="tcard-stars">${stars(item.rating || 5)}</div>
      ${cond}
      <p class="tcard-text">${item.content}</p>
      <footer class="tcard-footer">
        <div class="tcard-avatar">${initials(name)}</div>
        <div class="tcard-info">
          <strong>${name}</strong>
          <span>${loc}</span>
        </div>
      </footer>
    </article>`;
}

// ── VIDEO CARD HTML ────────────────────────────────────────────
function renderVideo(item, delay) {
  const embedUrl = toEmbedUrl(item.video_url);
  if (!embedUrl) return ''; // skip invalid
  return `
    <article class="vcard" style="animation-delay:${delay}s">
      <div class="vcard-embed">
        <iframe src="${embedUrl}" title="${item.title}"
          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
          allowfullscreen loading="lazy"></iframe>
      </div>
      <div class="vcard-body">
        ${item.category ? `<span class="vcard-category">${item.category}</span>` : ''}
        <h3 class="vcard-title">${item.title}</h3>
        ${item.content ? `<p class="vcard-desc">${item.content}</p>` : ''}
      </div>
    </article>`;
}

// ── BLOG CARD HTML ─────────────────────────────────────────────
function renderBlog(item, delay) {
  const coverHtml = item.cover_image
    ? `<img src="${item.cover_image}" alt="${item.title}" class="bcard-cover" loading="lazy"/>`
    : `<div class="bcard-cover-placeholder">📜</div>`;
  const authorDot = `<div class="bcard-author-dot">${initials(item.author)}</div>`;
  return `
    <article class="bcard" style="animation-delay:${delay}s">
      ${coverHtml}
      <div class="bcard-body">
        <div class="bcard-meta">
          ${item.category ? `<span class="bcard-cat">${item.category}</span>` : ''}
          <span class="bcard-date">${fmtDate(item.created_at)}</span>
          ${item.read_time ? `<span class="bcard-read">⏱ ${item.read_time}</span>` : ''}
        </div>
        <h3 class="bcard-title">${item.title}</h3>
        <p class="bcard-excerpt">${item.content.slice(0, 200)}${item.content.length > 200 ? '…' : ''}</p>
        <div class="bcard-author">
          ${authorDot}
          <span>By <strong>${item.author || 'AyuSutra Team'}</strong></span>
        </div>
      </div>
    </article>`;
}

// ── LOAD CONTENT ───────────────────────────────────────────────
async function loadContent(type) {
  const gridId = type === 'testimonial' ? 'testimonial-grid'
               : type === 'video'        ? 'video-grid'
               : 'blog-grid';
  const grid = document.getElementById(gridId);

  if (cache[type]) {
    renderItems(type, cache[type], grid);
    return;
  }

  grid.innerHTML = '<div class="m-loading"><span class="m-spinner"></span> Loading…</div>';

  try {
    const res  = await fetch(`/api/media?type=${type}`);
    const data = await res.json();
    const items = data.items || [];
    cache[type] = items;
    renderItems(type, items, grid);

    // Update stats
    const statEl = document.getElementById(`stat-${type}s`);
    if (statEl) statEl.textContent = items.length || '0';
  } catch (err) {
    grid.innerHTML = `<div class="m-empty"><span class="e-icon">⚠️</span><p>Could not load content. Please try again later.</p></div>`;
  }
}

function renderItems(type, items, grid) {
  if (!items.length) {
    const emojis = { testimonial: '🌿', video: '🎬', blog: '📖' };
    const labels = { testimonial: 'patient stories', video: 'videos', blog: 'articles' };
    grid.innerHTML = `<div class="m-empty"><span class="e-icon">${emojis[type]}</span><p>No ${labels[type]} published yet. Check back soon.</p></div>`;
    return;
  }
  let html = '';
  items.forEach((item, i) => {
    const delay = (i * 0.07).toFixed(2);
    if (type === 'testimonial') html += renderTestimonial(item, delay);
    else if (type === 'video')  html += renderVideo(item, delay);
    else                        html += renderBlog(item, delay);
  });
  grid.innerHTML = html;
}

// ── INITIAL LOAD ───────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  loadContent('testimonial');
  // Preload counts for all tabs
  ['video', 'blog'].forEach(async type => {
    try {
      const res  = await fetch(`/api/media?type=${type}&limit=1`);
      // We just want counts — load full list lazily on tab click
    } catch { /* silent */ }
  });
});
