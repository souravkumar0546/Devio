const BASE = '/api';

let authToken = localStorage.getItem('devio_token') || '';

export function setToken(token) {
  authToken = token;
  localStorage.setItem('devio_token', token);
}

export function getToken() {
  return authToken;
}

export function clearToken() {
  authToken = '';
  localStorage.removeItem('devio_token');
}

async function request(path, options = {}) {
  const headers = { 'Content-Type': 'application/json', ...options.headers };
  if (authToken) {
    headers['Authorization'] = `Bearer ${authToken}`;
  }
  const res = await fetch(`${BASE}${path}`, { headers, ...options });
  if (res.status === 401) {
    clearToken();
    window.location.reload();
    throw new Error('Session expired. Please login again.');
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res;
}

export async function login(name, employeeId, department) {
  const res = await request('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ name, employee_id: employeeId, department }),
  });
  const data = await res.json();
  setToken(data.token);
  return data;
}

export async function getModels() {
  const res = await request('/models');
  return res.json();
}

export async function createSession(modelId) {
  const res = await request('/sessions/', {
    method: 'POST',
    body: JSON.stringify({ model_id: modelId || '' }),
  });
  return res.json();
}

export async function listSessions() {
  const res = await request('/sessions/');
  return res.json();
}

export async function getSession(sessionId) {
  const res = await request(`/sessions/${sessionId}`);
  return res.json();
}

export async function switchModel(sessionId, modelId) {
  const res = await request(`/sessions/${sessionId}/model?model_id=${modelId}`, { method: 'PUT' });
  return res.json();
}

export async function sendMessage(sessionId, message, files = []) {
  const formData = new FormData();
  formData.append('message', message);
  for (const file of files) {
    formData.append('files', file);
  }
  // Don't set Content-Type — browser sets it with boundary for multipart
  const headers = {};
  if (authToken) {
    headers['Authorization'] = `Bearer ${authToken}`;
  }
  const res = await fetch(`${BASE}/chat/${sessionId}`, {
    method: 'POST',
    headers,
    body: formData,
  });
  if (res.status === 401) {
    clearToken();
    window.location.reload();
    throw new Error('Session expired. Please login again.');
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res.json();
}

export async function updateFieldValue(sessionId, fieldId, value) {
  const res = await request(`/sessions/${sessionId}/fields/${fieldId}`, {
    method: 'PUT',
    body: JSON.stringify({ value }),
  });
  return res.json();
}

export function getReportDownloadUrl(sessionId) {
  return `${BASE}/reports/${sessionId}/download`;
}
