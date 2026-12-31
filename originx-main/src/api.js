const BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1').replace(/\/+$/, '');
const SESSION_KEY = 'ox_session';

export class ApiError extends Error {
  constructor(status, code, message, details = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getSession() {
  for (const store of [localStorage, sessionStorage]) {
    try {
      const raw = store.getItem(SESSION_KEY);
      if (raw) return JSON.parse(raw);
    } catch { /* ignore */ }
  }
  return null;
}

export function setSession(session, remember = true) {
  clearSession();
  if (!session) return;
  const store = remember ? localStorage : sessionStorage;
  try {
    store.setItem(SESSION_KEY, JSON.stringify(session));
  } catch { /* ignore */ }
}

export function clearSession() {
  try {
    localStorage.removeItem(SESSION_KEY);
    sessionStorage.removeItem(SESSION_KEY);
  } catch { /* ignore */ }
}

async function parseJsonSafe(res) {
  const text = await res.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return { message: text };
  }
}

function toApiError(status, payload) {
  if (payload?.error) {
    return new ApiError(status, payload.error.code || 'api_error', payload.error.message || 'Request failed', payload.error.details);
  }
  if (Array.isArray(payload?.detail)) {
    const msg = payload.detail.map(d => `${(d.loc || []).slice(-1)[0] || 'field'}: ${d.msg}`).join('; ');
    return new ApiError(status, 'validation_error', msg || 'Validation failed', payload.detail);
  }
  if (typeof payload?.detail === 'string') {
    return new ApiError(status, 'api_error', payload.detail);
  }
  return new ApiError(status, 'api_error', payload?.message || `Request failed (${status})`);
}

let refreshing = null;

async function refreshTokens(session) {
  if (!session?.refresh_token) return null;
  if (refreshing) return refreshing;
  refreshing = (async () => {
    try {
      const res = await fetch(`${BASE}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: session.refresh_token }),
      });
      if (!res.ok) return null;
      const body = await parseJsonSafe(res);
      const next = body?.data;
      if (!next?.access_token) return null;
      const updated = { ...session, ...next };
      const remember = !!localStorage.getItem(SESSION_KEY);
      setSession(updated, remember);
      return updated;
    } catch {
      return null;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

export async function request(path, opts = {}, retry = true) {
  const session = getSession();
  const headers = new Headers(opts.headers || {});
  if (session?.access_token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${session.access_token}`);
  }
  if (session?.org_id && !headers.has('X-Organisation-Id')) {
    headers.set('X-Organisation-Id', session.org_id);
  }
  if (opts.body && !(opts.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...opts,
      headers,
      body: opts.body && !(opts.body instanceof FormData) && typeof opts.body !== 'string'
        ? JSON.stringify(opts.body)
        : opts.body,
    });
  } catch {
    throw new ApiError(0, 'network_error', 'Cannot reach the OriginX backend. Ensure the FastAPI server is running.');
  }

  if (res.status === 401 && retry && session?.refresh_token && !path.startsWith('/auth/')) {
    const refreshed = await refreshTokens(session);
    if (refreshed) return request(path, opts, false);
    clearSession();
    dispatchEvent(new CustomEvent('ox:expired'));
  }

  const payload = await parseJsonSafe(res);
  if (!res.ok) throw toApiError(res.status, payload);
  return payload?.data !== undefined ? payload : { data: payload };
}

export function uploadWithProgress(path, formData, onProgress) {
  return new Promise((resolve, reject) => {
    const session = getSession();
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${BASE}${path}`);
    if (session?.access_token) xhr.setRequestHeader('Authorization', `Bearer ${session.access_token}`);
    if (session?.org_id) xhr.setRequestHeader('X-Organisation-Id', session.org_id);

    xhr.upload.onprogress = e => {
      if (e.lengthComputable && onProgress) {
        onProgress(Math.round((e.loaded * 100) / e.total));
      }
    };
    xhr.onload = () => {
      let payload = null;
      try { payload = xhr.responseText ? JSON.parse(xhr.responseText) : null; } catch { /* ignore */ }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(payload?.data !== undefined ? payload : { data: payload });
      } else {
        if (xhr.status === 401) dispatchEvent(new CustomEvent('ox:expired'));
        reject(toApiError(xhr.status, payload));
      }
    };
    xhr.onerror = () => reject(new ApiError(0, 'network_error', 'Upload failed: cannot reach the OriginX backend.'));
    xhr.send(formData);
  });
}

export const api = {
  baseUrl: BASE,
  health: () => request('/health', {}, false).then(r => r.data),
  healthReady: () => request('/health/ready', {}, false).then(r => r.data),
  auth: {
    login: (email, password) => request('/auth/login', { method: 'POST', body: { email, password } }, false).then(r => r.data),
    register: payload => request('/auth/register', { method: 'POST', body: payload }, false).then(r => r.data),
    logout: () => request('/auth/logout', { method: 'POST' }).then(r => r.data),
    recover: email => request('/auth/recover', { method: 'POST', body: { email } }, false).then(r => r.data),
    me: () => request('/auth/me').then(r => r.data),
  },
  assets: {
    upload: (file, onProgress) => {
      const fd = new FormData();
      fd.append('file', file);
      return uploadWithProgress('/assets/upload', fd, onProgress).then(r => r.data);
    },
    list: (params = {}) => {
      const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v != null && v !== '')).toString();
      return request(`/assets${qs ? `?${qs}` : ''}`);
    },
    get: id => request(`/assets/${id}`).then(r => r.data),
    downloadUrl: id => request(`/assets/${id}/download-url`).then(r => r.data),
    contentUrl: id => `${BASE}/assets/${id}/content`,
    remove: id => request(`/assets/${id}`, { method: 'DELETE' }).then(r => r.data),
  },
  analysis: {
    create: payload => request('/analysis', { method: 'POST', body: payload }).then(r => r.data),
    list: (params = {}) => {
      const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v != null && v !== '')).toString();
      return request(`/analysis${qs ? `?${qs}` : ''}`);
    },
    get: id => request(`/analysis/${id}`).then(r => r.data),
    status: id => request(`/analysis/${id}/status`).then(r => r.data),
    results: id => request(`/analysis/${id}/results`).then(r => r.data),
    cancel: id => request(`/analysis/${id}/cancel`, { method: 'POST' }).then(r => r.data),
  },
  rights: {
    list: (q = '') => request(`/rights${q ? `?q=${encodeURIComponent(q)}` : ''}`),
    create: ({ title, owner, licence_status, file }) => {
      const fd = new FormData();
      fd.append('title', title);
      fd.append('owner', owner);
      fd.append('licence_status', licence_status);
      if (file) fd.append('file', file);
      return request('/rights', { method: 'POST', body: fd }).then(r => r.data);
    },
    update: (id, body) => request(`/rights/${id}`, { method: 'PUT', body }).then(r => r.data),
    remove: id => request(`/rights/${id}`, { method: 'DELETE' }).then(r => r.data),
  },
  consent: {
    list: () => request('/consent'),
    create: body => request('/consent', { method: 'POST', body }).then(r => r.data),
    update: (id, body) => request(`/consent/${id}`, { method: 'PUT', body }).then(r => r.data),
    revoke: id => request(`/consent/${id}/revoke`, { method: 'POST' }).then(r => r.data),
  },
  policies: {
    list: (region = '') => request(`/policies${region ? `?region=${encodeURIComponent(region)}` : ''}`).then(r => r.data),
    get: id => request(`/policies/${id}`).then(r => r.data),
    create: body => request('/policies', { method: 'POST', body }).then(r => r.data),
    evaluate: (id, facts) => request(`/policies/${id}/evaluate`, { method: 'POST', body: { facts } }).then(r => r.data),
  },
  reviews: {
    list: () => request('/reviews').then(r => r.data),
    create: body => request('/reviews', { method: 'POST', body }).then(r => r.data),
  },
  provenance: {
    graph: (assetId, relation = '', depth = 3) => {
      const qs = new URLSearchParams({ depth: String(depth), ...(relation ? { relation } : {}) }).toString();
      return request(`/provenance/${assetId}?${qs}`).then(r => r.data);
    },
    history: assetId => request(`/provenance/${assetId}/history`).then(r => r.data),
    publish: assetId => request(`/provenance/${assetId}/publish`, { method: 'POST' }).then(r => r.data),
  },
  evidence: {
    get: analysisId => request(`/evidence/${analysisId}`).then(r => r.data),
    verify: analysisId => request(`/evidence/${analysisId}/verify`, { method: 'POST' }).then(r => r.data),
    downloadUrl: (analysisId, format = 'zip') => `${BASE}/evidence/${analysisId}/download?format=${format}`,
  },
  users: {
    list: () => request('/users').then(r => r.data),
    add: body => request('/users', { method: 'POST', body }).then(r => r.data),
    changeRole: (id, role) => request(`/users/${id}`, { method: 'PUT', body: { role } }).then(r => r.data),
    remove: id => request(`/users/${id}`, { method: 'DELETE' }).then(r => r.data),
  },
};
