/* RailGuard shared client utilities */
(function () {
  'use strict';

  const RailGuard = {};

  RailGuard.api = async function (path, options = {}) {
    const opts = Object.assign({ headers: {} }, options);
    if (opts.body && !(opts.body instanceof FormData)) {
      opts.headers['Content-Type'] = 'application/json';
      if (typeof opts.body !== 'string') opts.body = JSON.stringify(opts.body);
    }
    let res;
    try {
      res = await fetch(path, opts);
    } catch (err) {
      throw new Error('Network error: unable to reach the server.');
    }
    let payload = null;
    try { payload = await res.json(); } catch (e) { payload = null; }
    if (!res.ok || !payload || payload.success === false) {
      const msg = (payload && payload.error) || ('Request failed (' + res.status + ')');
      const error = new Error(msg);
      error.status = res.status;
      throw error;
    }
    return payload.data !== undefined ? payload.data : payload;
  };

  RailGuard.esc = function (value) {
    if (value === null || value === undefined) return '';
    return String(value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  };

  RailGuard.toast = function (message, type = 'success', timeout = 3800) {
    let stack = document.querySelector('.toast-stack');
    if (!stack) {
      stack = document.createElement('div');
      stack.className = 'toast-stack';
      document.body.appendChild(stack);
    }
    const icons = { success: 'fa-circle-check', error: 'fa-circle-exclamation', info: 'fa-circle-info', warn: 'fa-triangle-exclamation' };
    const el = document.createElement('div');
    el.className = 'toast ' + type;
    el.innerHTML = '<i class="fa-solid ' + (icons[type] || icons.info) + '"></i><div>' + RailGuard.esc(message) + '</div>';
    stack.appendChild(el);
    setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .25s'; setTimeout(() => el.remove(), 260); }, timeout);
  };

  RailGuard.fmtBytes = function (bytes) {
    const n = Number(bytes) || 0;
    if (n < 1024) return n + ' B';
    const units = ['KB', 'MB', 'GB', 'TB'];
    let size = n / 1024, i = 0;
    while (size >= 1024 && i < units.length - 1) { size /= 1024; i++; }
    return size.toFixed(1) + ' ' + units[i];
  };

  RailGuard.fmtNumber = function (n) {
    return (Number(n) || 0).toLocaleString();
  };

  RailGuard.fmtDate = function (value) {
    if (!value) return '—';
    const d = new Date(value);
    if (isNaN(d.getTime())) return String(value);
    return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }) +
      ' ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
  };

  RailGuard.statusBadge = function (status) {
    const map = {
      completed: ['badge-success', 'fa-circle-check'],
      uploaded: ['badge-info', 'fa-file-arrow-up'],
      processing: ['badge-warning', 'fa-spinner fa-spin'],
      running: ['badge-warning', 'fa-spinner fa-spin'],
      queued: ['badge-muted', 'fa-clock'],
      failed: ['badge-danger', 'fa-circle-xmark'],
      cancelled: ['badge-muted', 'fa-ban'],
      cleaned: ['badge-success', 'fa-broom'],
      available: ['badge-success', 'fa-circle-check'],
      unavailable: ['badge-danger', 'fa-circle-xmark'],
    };
    const entry = map[status] || ['badge-muted', 'fa-circle'];
    const label = String(status || 'unknown').replace(/_/g, ' ');
    return '<span class="badge ' + entry[0] + '"><i class="fa-solid ' + entry[1] + '"></i>' + RailGuard.esc(label) + '</span>';
  };

  RailGuard.initSidebar = function () {
    const sidebar = document.querySelector('.sidebar');
    const toggle = document.querySelector('.sidebar-toggle');
    if (!sidebar) return;
    const key = 'railguard-sidebar-collapsed';
    if (localStorage.getItem(key) === '1') {
      sidebar.classList.add('collapsed');
      document.body.classList.add('sidebar-collapsed');
    }
    if (toggle) {
      toggle.addEventListener('click', function () {
        sidebar.classList.toggle('collapsed');
        document.body.classList.toggle('sidebar-collapsed');
        localStorage.setItem(key, sidebar.classList.contains('collapsed') ? '1' : '0');
      });
    }
  };

  RailGuard.countUp = function (el, target) {
    if (!el) return;
    const end = Number(target) || 0;
    const dur = 600, start = performance.now();
    function step(now) {
      const p = Math.min((now - start) / dur, 1);
      el.textContent = Math.round(end * p).toLocaleString();
      if (p < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  };

  RailGuard.confirm = function (title, message, confirmLabel = 'Confirm') {
    return new Promise((resolve) => {
      const overlay = document.createElement('div');
      overlay.className = 'modal-overlay';
      overlay.innerHTML =
        '<div class="modal"><h3>' + RailGuard.esc(title) + '</h3><p>' + RailGuard.esc(message) + '</p>' +
        '<div class="modal-actions"><button class="btn btn-secondary" data-act="cancel">Cancel</button>' +
        '<button class="btn btn-danger" data-act="ok">' + RailGuard.esc(confirmLabel) + '</button></div></div>';
      document.body.appendChild(overlay);
      overlay.addEventListener('click', (e) => {
        const act = e.target.getAttribute('data-act');
        if (act === 'ok') { overlay.remove(); resolve(true); }
        else if (act === 'cancel' || e.target === overlay) { overlay.remove(); resolve(false); }
      });
    });
  };

  RailGuard.param = function (name) {
    return new URLSearchParams(window.location.search).get(name);
  };

  RailGuard.requireDataset = function (selector, datasets, options) {
    const select = document.querySelector(selector);
    if (!select) return;
    const opts = options || {};
    if (!datasets.length) {
      select.innerHTML = '<option value="">No datasets available</option>';
      return;
    }
    let html = opts.placeholder ? '<option value="">' + RailGuard.esc(opts.placeholder) + '</option>' : '';
    datasets.forEach((d) => {
      html += '<option value="' + RailGuard.esc(d.id) + '">' + RailGuard.esc(d.name) + ' (' + RailGuard.fmtNumber(d.row_count) + ' rows)</option>';
    });
    select.innerHTML = html;
    const wanted = opts.selected || RailGuard.param('dataset');
    if (wanted && datasets.some((d) => d.id === wanted)) select.value = wanted;
    else if (!opts.placeholder && datasets.length) select.value = datasets[0].id;
  };

  document.addEventListener('DOMContentLoaded', RailGuard.initSidebar);

  window.RailGuard = RailGuard;
})();
