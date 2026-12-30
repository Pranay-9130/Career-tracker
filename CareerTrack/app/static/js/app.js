function getCookie(name) {
  const match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
  return match ? decodeURIComponent(match[2]) : null;
}

function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

async function apiFetch(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  const method = (options.method || 'GET').toUpperCase();
  if (method !== 'GET' && method !== 'HEAD') {
    const csrf = getCookie('csrf_token');
    if (csrf) headers['X-CSRF-Token'] = csrf;
    if (!(options.body instanceof FormData) && !headers['Content-Type']) {
      headers['Content-Type'] = 'application/json';
    }
  }

  let res = await fetch(url, { ...options, headers, credentials: 'same-origin' });
  if (res.status === 401 && !url.includes('/api/auth/')) {
    const ref = await fetch('/api/auth/refresh', { method: 'POST', credentials: 'same-origin' });
    if (ref.ok) {
      const csrf = getCookie('csrf_token');
      if (csrf && method !== 'GET') headers['X-CSRF-Token'] = csrf;
      res = await fetch(url, { ...options, headers, credentials: 'same-origin' });
    } else {
      window.location.href = '/login';
      return null;
    }
  }

  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || data.message || 'Request failed');
    }
    return data;
  }
  return res;
}

function statusBadgeClass(status) {
  if (!status) return 'badge';
  if (['Selected', 'Offer Received', 'Offer Accepted'].includes(status)) return 'badge badge-success';
  if (['Shortlisted', 'Interview Scheduled', 'Interview In Progress', 'HR Round'].includes(status)) return 'badge badge-primary';
  if (['Assessment Scheduled', 'Assessment Completed', 'Under Review'].includes(status)) return 'badge badge-info';
  if (['Rejected', 'Offer Declined'].includes(status)) return 'badge badge-danger';
  if (['On Hold', 'No Response'].includes(status)) return 'badge badge-warning';
  return 'badge';
}

function openModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add('open');
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove('open');
}

function initTheme() {
  const saved = localStorage.getItem('ct_theme') || 'light';
  document.documentElement.setAttribute('data-theme', saved);
}

function toggleTheme() {
  const current = document.documentElement.getAttribute('data-theme') || 'light';
  const next = current === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  localStorage.setItem('ct_theme', next);
}

async function logoutUser() {
  await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' });
  window.location.href = '/login';
}

async function loadNotifications() {
  try {
    const res = await apiFetch('/api/calendar/notifications');
    if (!res) return;
    const badge = document.getElementById('notif-badge');
    if (badge) {
      badge.textContent = res.data.unread_count;
      badge.style.display = res.data.unread_count > 0 ? 'inline-flex' : 'none';
    }
  } catch (_) {}
}

async function submitQuickAddApp(e) {
  e.preventDefault();
  const form = e.target;
  const payload = {
    company_name: form.company_name.value.trim(),
    job_title: form.job_title.value.trim(),
    applied_date: form.applied_date.value,
    status: form.status.value,
    application_source: form.application_source.value,
    job_type: form.job_type.value,
    work_mode: form.work_mode.value,
    priority: form.priority.value,
    application_url: form.application_url.value.trim() || null,
    ignore_duplicate_warning: form.dataset.ignoreDup === '1',
  };
  try {
    const res = await apiFetch('/api/applications', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    if (res.duplicate_warning) {
      if (confirm(`Potential duplicate detected (${res.duplicates.length} matching record(s)). Create anyway?`)) {
        form.dataset.ignoreDup = '1';
        return submitQuickAddApp(e);
      }
      return;
    }
    form.dataset.ignoreDup = '0';
    form.reset();
    closeModal('quick-add-modal');
    showToast('Application added successfully', 'success');
    if (typeof window.onApplicationAdded === 'function') {
      window.onApplicationAdded();
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  initTheme();
  if (window.lucide) lucide.createIcons();
  const sidebarToggle = document.getElementById('sidebar-toggle');
  const sidebar = document.getElementById('sidebar');
  if (sidebarToggle && sidebar) {
    sidebarToggle.addEventListener('click', () => {
      if (window.innerWidth <= 900) {
        sidebar.classList.toggle('mobile-open');
      } else {
        sidebar.classList.toggle('collapsed');
      }
    });
  }
  const globalSearch = document.getElementById('global-search');
  if (globalSearch) {
    globalSearch.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && globalSearch.value.trim()) {
        window.location.href = `/applications?q=${encodeURIComponent(globalSearch.value.trim())}`;
      }
    });
  }
  if (document.getElementById('notif-badge')) {
    loadNotifications();
  }
});
