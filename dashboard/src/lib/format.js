const IST = 'Asia/Kolkata'

export function formatTime(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString('en-IN', {
    timeZone: IST,
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  })
}

export function formatDay(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  const day = date.toLocaleDateString('en-CA', { timeZone: IST })
  const today = new Date().toLocaleDateString('en-CA', { timeZone: IST })
  const yesterdayDate = new Date(Date.now() - 86400000)
  const yesterday = yesterdayDate.toLocaleDateString('en-CA', { timeZone: IST })
  if (day === today) return 'Today'
  if (day === yesterday) return 'Yesterday'
  return date.toLocaleDateString('en-GB', {
    timeZone: IST,
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}

export function formatStamp(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleString('en-IN', {
    timeZone: IST,
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  })
}

export function dayKey(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString('en-CA', { timeZone: IST })
}

export function phoneLabel(number) {
  if (!number) return ''
  return number.startsWith('+') ? number : `+${number}`
}

const URL_RE = /(https?:\/\/[^\s]+)/g

export function linkify(text) {
  if (!text) return []
  return text.split(URL_RE).map((part, index) => ({
    key: `${index}-${part.slice(0, 12)}`,
    text: part,
    href: part.startsWith('http://') || part.startsWith('https://') ? part : null,
  }))
}
