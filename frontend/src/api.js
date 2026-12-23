export const PREVIEW_MODE = __PREVIEW_MODE__
const base = __API_BASE_URL__

async function request(path, options = {}) {
  const response = await fetch(`${base}${path}`, { credentials: 'include', ...options })
  const payload = response.status === 204 ? null : await response.json().catch(() => ({}))
  if (!response.ok) {
    const error = new Error(payload?.detail || payload?.message || `Request failed (${response.status})`)
    error.status = response.status
    throw error
  }
  return payload
}

export const api = {
  session: () => request('/api/auth/session'),
  login: (username, password) => request('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username, password }) }),
  logout: () => request('/api/auth/logout', { method: 'POST' }),
  accounts: () => request('/api/accounts'),
  updateAccount: (id, body) => request(`/api/accounts/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  disconnectAccount: (id) => request(`/api/accounts/${id}`, { method: 'DELETE' }),
  connect: async () => {
    const { authorization_url } = await request('/api/oauth/start')
    window.location.assign(authorization_url)
  },
  upload: (file, kind) => {
    const form = new FormData()
    form.append('file', file)
    return request(`/api/assets?kind=${kind}`, { method: 'POST', body: form })
  },
  campaigns: () => request('/api/campaigns'),
  createCampaign: (body) => request('/api/campaigns', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  queue: () => request('/api/queue?limit=2000'),
  retryCampaign: (id) => request(`/api/campaigns/${id}/retry`, { method: 'POST' }),
  resolveJob: (id, body) => request(`/api/queue/${id}/resolve`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  analytics: () => request('/api/analytics'),
  health: () => request('/api/health'),
}
