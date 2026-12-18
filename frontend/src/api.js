const API_BASE = '/api';

export function getStoredSession() {
  try {
    const raw = localStorage.getItem('topshiriq_session');
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function saveSession(session) {
  localStorage.setItem('topshiriq_session', JSON.stringify(session));
}

export function clearSession() {
  localStorage.removeItem('topshiriq_session');
}

async function request(path, options = {}) {
  const session = getStoredSession();
  const headers = { ...(options.headers || {}) };

  if (session?.access_token) {
    headers['Authorization'] = `Bearer ${session.access_token}`;
  }

  if (!(options.body instanceof FormData) && options.body !== undefined && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 401 && path !== '/auth/admin/login' && path !== '/auth/student/login') {
    clearSession();
    window.dispatchEvent(new Event('topshiriq:unauthorized'));
  }

  const contentType = res.headers.get('content-type') || '';
  let data = null;
  if (contentType.includes('application/json')) {
    data = await res.json();
  } else {
    data = await res.text();
  }

  if (!res.ok) {
    const message =
      (data && typeof data === 'object' && (data.detail || data.message)) ||
      (typeof data === 'string' && data) ||
      `So‘rovda xatolik (${res.status})`;
    throw new Error(message);
  }

  return data;
}

async function downloadFile(path, fallbackFilename) {
  const session = getStoredSession();
  const headers = {};
  if (session?.access_token) {
    headers['Authorization'] = `Bearer ${session.access_token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { headers });

  if (res.status === 401) {
    clearSession();
    window.dispatchEvent(new Event('topshiriq:unauthorized'));
    throw new Error('Sessiya muddati tugagan. Qaytadan kiring.');
  }

  if (!res.ok) {
    let errMsg = 'Faylni yuklab olishda xatolik yuz berdi.';
    try {
      const ct = res.headers.get('content-type') || '';
      if (ct.includes('application/json')) {
        const errData = await res.json();
        errMsg = errData.detail || errData.message || errMsg;
      }
    } catch {
      // ignore parse errors
    }
    throw new Error(errMsg);
  }

  const blob = await res.blob();
  const disposition = res.headers.get('content-disposition') || '';
  const utf8Match = disposition.match(/filename\*=UTF-8''([^;\n]+)/i);
  const asciiMatch = disposition.match(/filename="?([^";\n]+)"?/i);
  const filename = utf8Match
    ? decodeURIComponent(utf8Match[1])
    : asciiMatch
    ? asciiMatch[1]
    : fallbackFilename;

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const api = {
  // Public
  getGroups: () => request('/groups'),

  // Auth
  adminLogin: (username, password) =>
    request('/auth/admin/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  studentLogin: (username, password) =>
    request('/auth/student/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),

  // Student
  getStudentMe: () => request('/student/me'),
  getStudentAssignments: () => request('/student/assignments'),
  getLeaderboard: () => request('/student/leaderboard'),
  downloadSampleFile: (assignmentId, filename) =>
    downloadFile(`/student/assignments/${assignmentId}/sample`, filename || 'namuna'),
  submitAssignment: (assignmentId, file) => {
    const formData = new FormData();
    formData.append('file', file);
    return request(`/student/assignments/${assignmentId}/submit`, {
      method: 'POST',
      body: formData,
    });
  },

  // Admin
  getDashboard: (groupId) =>
    request(`/admin/dashboard${groupId ? `?group_id=${groupId}` : ''}`),
  getAdminGroups: () => request('/admin/groups'),
  updateGroup: (groupId, name) =>
    request(`/admin/groups/${groupId}`, {
      method: 'PUT',
      body: JSON.stringify({ name }),
    }),
  getAdminAssignments: (groupId) =>
    request(`/admin/assignments${groupId ? `?group_id=${groupId}` : ''}`),
  createAssignment: (formData) =>
    request('/admin/assignments', {
      method: 'POST',
      body: formData,
    }),
  updateAssignment: (id, formData) =>
    request(`/admin/assignments/${id}`, {
      method: 'PUT',
      body: formData,
    }),
  deleteAssignment: (id) =>
    request(`/admin/assignments/${id}`, {
      method: 'DELETE',
    }),
  getAdminResults: (groupId, search) => {
    const params = new URLSearchParams();
    if (groupId) params.set('group_id', groupId);
    if (search) params.set('search', search);
    const qs = params.toString();
    return request(`/admin/results${qs ? `?${qs}` : ''}`);
  },
  getStudentSubmissions: (studentId) =>
    request(`/admin/students/${studentId}/submissions`),
  overrideSubmission: (submissionId, status, feedback_message) =>
    request(`/admin/submissions/${submissionId}/override`, {
      method: 'PUT',
      body: JSON.stringify({ status, feedback_message }),
    }),
  downloadSubmission: (submissionId, filename) =>
    downloadFile(`/admin/submissions/${submissionId}/download`, filename || 'topshiriq'),
  exportResults: (format, groupId, search) => {
    const params = new URLSearchParams({ format });
    if (groupId) params.set('group_id', groupId);
    if (search) params.set('search', search);
    return downloadFile(`/admin/results/export?${params.toString()}`, `natijalar.${format}`);
  },
  exportCredentials: (format, groupId) => {
    const params = new URLSearchParams({ format });
    if (groupId) params.set('group_id', groupId);
    return downloadFile(
      `/admin/credentials/export?${params.toString()}`,
      `talabalar_login_parol.${format}`
    );
  },
  getAlerts: () => request('/admin/alerts'),
  resolveAlert: (alertId) =>
    request(`/admin/alerts/${alertId}/resolve`, {
      method: 'PUT',
    }),
  changeAdminPassword: (current_password, new_password) =>
    request('/admin/password', {
      method: 'PUT',
      body: JSON.stringify({ current_password, new_password }),
    }),
};
