const BASE_URL = import.meta.env.VITE_API_URL || ''

const handleApiResponse = async (res) => {
  if (res.status === 401 || res.status === 403) {
    const err = await res.json().catch(() => null)
    const detail = err?.detail
    const message = (typeof detail === 'string' ? detail : detail?.message) || 'Unauthorized'
    if (res.status === 401 && window.location.pathname !== '/login') {
      window.location.href = '/login'
    }
    throw new Error(message)
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    const detail = Array.isArray(err.detail) ? err.detail.join('\n') : err.detail
    throw new Error(detail || 'Request failed')
  }
  if (res.status === 204) return null
  return res.json()
}

const api = async (url, method = 'GET', body = null) => {
  const options = {
    method,
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
  }
  if (body) options.body = JSON.stringify(body)
  const res = await fetch(`${BASE_URL}${url}`, options)
  return handleApiResponse(res)
}

export const login = (data) => api('/system/auth/login', 'POST', data)
export const logout = () => api('/system/auth/logout', 'POST')
export const getMe = () => api('/system/auth/me')

export const getStats = (period = 'all') => api(`/system/stats?period=${encodeURIComponent(period)}`)

export const listConversations = ({ q = '', page = 1, limit = 40 } = {}) => {
  const params = new URLSearchParams({ q, page: String(page), limit: String(limit) })
  return api(`/system/conversations?${params.toString()}`)
}

export const getMessages = (number, { limit = 80, before } = {}) => {
  const params = new URLSearchParams({ limit: String(limit) })
  if (before) params.set('before', before)
  return api(`/system/conversations/${encodeURIComponent(number)}/messages?${params.toString()}`)
}

export const listContacts = ({ q = '', page = 1, limit = 50 } = {}) => {
  const params = new URLSearchParams({ q, page: String(page), limit: String(limit) })
  return api(`/system/contacts?${params.toString()}`)
}

export const updateContact = (number, body) =>
  api(`/system/contacts/${encodeURIComponent(number)}`, 'PATCH', body)

export const listTemplates = () => api('/system/templates')
