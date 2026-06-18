/* ============================================================
   AyuSutra — Error Page Interactions
   Floating particles & subtle animations
   ============================================================ */

'use strict';

// ── Dynamic floating particles ───────────────────────────────
(function createParticles() {
  const container = document.getElementById('particleContainer');
  if (!container) return;

  const PARTICLE_COUNT = 12;
  const COLORS = ['#D4A017', '#E8760A', '#F5EDD8', '#A07820'];

  for (let i = 0; i < PARTICLE_COUNT; i++) {
    const dot = document.createElement('div');
    dot.className = 'particle';

    // Random properties
    const size = Math.random() * 6 + 3;
    const left = Math.random() * 100;
    const delay = Math.random() * 20;
    const duration = Math.random() * 15 + 12;
    const color = COLORS[Math.floor(Math.random() * COLORS.length)];

    dot.style.cssText = `
      width: ${size}px;
      height: ${size}px;
      background: ${color};
      left: ${left}%;
      bottom: -10px;
      animation: floatUp ${duration}s linear ${delay}s infinite;
    `;

    container.appendChild(dot);
  }
})();

// ── Gentle parallax on mouse move ────────────────────────────
(function parallaxEffect() {
  const mandala = document.querySelector('.error-mandala');
  if (!mandala) return;

  document.addEventListener('mousemove', function (e) {
    const x = (e.clientX / window.innerWidth - 0.5) * 12;
    const y = (e.clientY / window.innerHeight - 0.5) * 12;
    mandala.style.transform = `translate(${x}px, ${y}px)`;
  });
})();

// ── Auto-redirect countdown (optional, only if element exists) ─
(function countdown() {
  const el = document.getElementById('redirectCountdown');
  if (!el) return;

  let seconds = parseInt(el.dataset.seconds || '15', 10);
  el.textContent = seconds;

  const timer = setInterval(function () {
    seconds--;
    el.textContent = seconds;
    if (seconds <= 0) {
      clearInterval(timer);
      window.location.href = '/';
    }
  }, 1000);
})();
