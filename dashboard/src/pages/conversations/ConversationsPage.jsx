import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { ChevronLeft, Download, FileText, Loader2, MessageSquare, Search } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { getMessages, listConversations } from '@/lib/api'
import { dayKey, formatDay, formatStamp, formatTime, linkify, phoneLabel } from '@/lib/format'
import { cn } from '@/lib/utils'

const SEND_ENABLED = import.meta.env.VITE_ENABLE_DASHBOARD_SEND === 'true'

function StatusMark({ status }) {
  if (!status) return null
  if (status === 'failed') return <span className="text-red-600">Failed</span>
  if (status === 'read') return <span className="text-sky-600">✓✓</span>
  if (status === 'delivered') return <span>✓✓</span>
  return <span>✓</span>
}

function MessageText({ text }) {
  if (!text) return null
  return (
    <div className="whitespace-pre-wrap break-words leading-relaxed">
      {linkify(text).map((part) => part.href ? (
        <a key={part.key} href={part.href} target="_blank" rel="noreferrer" className="underline break-all">{part.text}</a>
      ) : (
        <span key={part.key}>{part.text}</span>
      ))}
    </div>
  )
}

function overlaps(left, right) {
  if (!left || !right) return false
  const a = left.trim().slice(0, 80)
  const b = right.trim().slice(0, 80)
  return a.slice(0, 40) === b.slice(0, 40) || a.startsWith(b.slice(0, 40)) || b.startsWith(a.slice(0, 40))
}

function kindLabel(kind) {
  if (kind === 'audio') return 'Voice note'
  if (kind === 'image') return 'Image'
  if (kind === 'video') return 'Video'
  if (kind === 'document') return 'Document'
  return 'File'
}

function MediaBlock({ message }) {
  const media = message.media
  if (!media) return null
  const caption = message.text && !overlaps(message.text, message.transcript) ? message.text : ''
  if (!media.url) {
    return (
      <div className="mb-1">
        <div className="rounded-lg border border-dashed border-black/15 bg-black/5 px-3 py-2 text-xs">
          <div className="font-medium">{kindLabel(media.kind)}{media.filename ? ` · ${media.filename}` : ''}</div>
          <div className="mt-0.5 opacity-70">Not in storage</div>
          {media.original_url && (
            <a href={media.original_url} target="_blank" rel="noreferrer" className="mt-1 inline-block underline">Open original</a>
          )}
        </div>
        {caption ? <div className="mt-1"><MessageText text={caption} /></div> : null}
      </div>
    )
  }
  if (media.kind === 'image') {
    return (
      <div className="mb-1">
        <a href={media.url} target="_blank" rel="noreferrer">
          <img src={media.url} alt={media.filename || 'Image'} className="max-h-64 max-w-full rounded-lg object-cover" />
        </a>
        {caption ? <div className="mt-1"><MessageText text={caption} /></div> : null}
      </div>
    )
  }
  if (media.kind === 'audio') {
    return <audio controls preload="none" src={media.url} className="mb-1 max-w-full" />
  }
  if (media.kind === 'video') {
    return (
      <div className="mb-1">
        <video controls preload="none" src={media.url} className="max-h-64 max-w-full rounded-lg" />
        {caption ? <div className="mt-1"><MessageText text={caption} /></div> : null}
      </div>
    )
  }
  return (
    <div className="mb-1">
      <a href={media.url} target="_blank" rel="noreferrer" className="flex items-center gap-2 rounded-lg border bg-white/70 px-3 py-2 text-xs">
        <FileText className="h-4 w-4 shrink-0" />
        <span className="truncate flex-1">{media.filename || 'Document'}</span>
        <Download className="h-3.5 w-3.5" />
      </a>
      {caption ? <div className="mt-1"><MessageText text={caption} /></div> : null}
    </div>
  )
}

function Translation({ translation, force }) {
  const [manual, setManual] = useState(null)
  if (!translation?.en) return null
  const shown = manual === null ? force : manual
  return (
    <div className="mt-1">
      <button type="button" className="text-[11px] text-[#0E7C75]" onClick={() => setManual(!shown)}>
        {shown ? 'Hide translation' : `Translate (${translation.lang})`}
      </button>
      {shown && (
        <div className="mt-1 whitespace-pre-wrap border-l-2 border-[#53bdeb] pl-2 text-[13px]">
          <span className="block text-[10px] uppercase tracking-wide text-[#667781]">English</span>
          {translation.en}
        </div>
      )}
    </div>
  )
}

function Bubble({ message, translateAll }) {
  if (message.direction === 'note' || message.direction === 'held') {
    return (
      <div className="flex justify-center">
        <div className="max-w-[80%] rounded-full bg-[#efeae2] px-3 py-1 text-center text-xs text-[#667781]">
          <span className="font-semibold uppercase tracking-wide">{message.direction === 'held' ? 'Held' : 'Note'}</span>
          <span className="mx-1">·</span>
          {message.text}
          <span className="ml-2 opacity-70">{formatTime(message.ts)}</span>
        </div>
      </div>
    )
  }
  const outbound = message.direction === 'out'
  const showBody = message.text && !message.media && !overlaps(message.text, message.transcript)
  return (
    <div className={cn('flex', outbound ? 'justify-end' : 'justify-start')}>
      <div className={cn(
        'max-w-[78%] rounded-lg px-3 py-2 text-sm shadow-sm',
        outbound ? 'bg-[#d9fdd3] text-[#111b21]' : 'bg-white text-[#111b21]'
      )}>
        {message.template && (
          <div className="mb-1 inline-flex rounded border border-black/10 px-1.5 py-0.5 text-[10px] uppercase tracking-wide text-[#667781]">
            template {message.template}
          </div>
        )}
        <MediaBlock message={message} />
        {showBody ? <MessageText text={message.text} /> : null}
        <Translation translation={message.translation} force={translateAll} />
        {message.transcript && (
          <div className="mt-1 border-l-2 border-[#0E7C75] pl-2 text-[13px]">
            <span className="block text-[10px] uppercase tracking-wide text-[#667781]">Transcript</span>
            {message.transcript}
            <Translation translation={message.transcript_translation} force={translateAll} />
          </div>
        )}
        <div className="mt-1 flex items-center justify-end gap-1 text-[10px] text-[#667781]">
          <span>{formatTime(message.ts)}</span>
          {outbound && <StatusMark status={message.status} />}
        </div>
      </div>
    </div>
  )
}

export default function ConversationsPage() {
  const [params, setParams] = useSearchParams()
  const active = params.get('number') || ''
  const [search, setSearch] = useState(params.get('q') || '')
  const [debounced, setDebounced] = useState(search)
  const [scope, setScope] = useState(active)
  const [translateAll, setTranslateAll] = useState(() => {
    try { return sessionStorage.getItem(`clara-tr:${active}`) === '1' } catch { return false }
  })
  const [before, setBefore] = useState(null)
  const [older, setOlder] = useState([])
  const scroller = useRef(null)

  if (scope !== active) {
    setScope(active)
    setBefore(null)
    setOlder([])
    try { setTranslateAll(sessionStorage.getItem(`clara-tr:${active}`) === '1') } catch { setTranslateAll(false) }
  }

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(search), 250)
    return () => clearTimeout(timer)
  }, [search])

  const conversations = useQuery({
    queryKey: ['conversations', debounced],
    queryFn: () => listConversations({ q: debounced, limit: 50 }),
    refetchInterval: 8000,
  })

  const thread = useQuery({
    queryKey: ['messages', active],
    queryFn: () => getMessages(active, { limit: 80 }),
    enabled: Boolean(active),
    refetchInterval: 8000,
  })

  const messages = useMemo(() => {
    const latest = thread.data?.messages || []
    const seen = new Set()
    const merged = []
    for (const message of [...older, ...latest]) {
      if (seen.has(message._id)) continue
      seen.add(message._id)
      merged.push(message)
    }
    merged.sort((a, b) => (a.timestamp || 0) - (b.timestamp || 0))
    return merged
  }, [older, thread.data])

  useEffect(() => {
    if (scroller.current && !before) {
      scroller.current.scrollTop = scroller.current.scrollHeight
    }
  }, [messages, active, before])

  const hasTranslation = messages.some((message) => message.translation?.en || message.transcript_translation?.en)

  function toggleTranslateAll(checked) {
    setTranslateAll(checked)
    try { sessionStorage.setItem(`clara-tr:${active}`, checked ? '1' : '0') } catch { /* private mode */ }
  }

  const rows = conversations.data?.results || []
  const selected = rows.find((row) => row.number === active) || (active ? { number: active, name: phoneLabel(active) } : null)

  function openConversation(number) {
    const next = new URLSearchParams(params)
    if (number) next.set('number', number)
    else next.delete('number')
    setParams(next, { replace: true })
  }

  async function loadOlder() {
    const first = messages[0]
    if (!first?.ts) return
    const page = await getMessages(active, { limit: 80, before: first.ts })
    setBefore(first.ts)
    setOlder((current) => [...(page.messages || []), ...current])
  }

  return (
    <div className="flex h-full min-h-0 bg-white/70">
      <aside className={cn('w-full md:w-80 lg:w-96 shrink-0 border-r flex flex-col min-h-0 bg-white', active && 'hidden md:flex')}>
        <div className="p-4 border-b">
          <h1 className="text-xl font-bold font-display mb-3">Conversations</h1>
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search name, number, or text" className="pl-9 bg-white" />
          </div>
        </div>
        <div className="flex-1 overflow-y-auto">
          {conversations.isLoading && <div className="p-6 flex justify-center text-muted-foreground"><Loader2 className="h-5 w-5 animate-spin" /></div>}
          {!conversations.isLoading && rows.length === 0 && <p className="p-6 text-sm text-muted-foreground text-center">No conversations yet.</p>}
          {rows.map((row) => (
            <button key={row.number} type="button" onClick={() => openConversation(row.number)} className={cn('w-full text-left flex gap-3 px-4 py-3 border-b hover:bg-[#f5f7f6]', active === row.number && 'bg-[rgb(var(--violet-rgb)/0.1)]')}>
              <div className="h-10 w-10 rounded-full shrink-0 grid place-items-center text-white font-semibold" style={{ background: '#0E7C75' }}>
                {(row.name || '?').slice(0, 1).toUpperCase()}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-2">
                  <p className="font-semibold text-sm truncate">{row.name}</p>
                  <span className="text-[10px] text-muted-foreground shrink-0">{formatStamp(row.last_message_at)}</span>
                </div>
                <p className="text-xs text-muted-foreground font-mono">{phoneLabel(row.number)}</p>
                <p className="text-xs text-[#667781] truncate">{row.last_direction === 'out' ? 'You: ' : ''}{row.last_preview || 'No text'}</p>
              </div>
            </button>
          ))}
        </div>
      </aside>

      <section className={cn('flex-1 min-w-0 flex flex-col min-h-0', !active && 'hidden md:flex')}>
        {!selected ? (
          <div className="m-auto text-center text-muted-foreground px-6">
            <MessageSquare className="mx-auto h-10 w-10 mb-3 opacity-40" />
            <p>Select a conversation</p>
          </div>
        ) : (
          <>
            <header className="h-16 shrink-0 border-b bg-white/95 px-3 flex items-center gap-3">
              <button type="button" className="md:hidden p-1" onClick={() => openConversation('')} aria-label="Back">
                <ChevronLeft className="h-5 w-5" />
              </button>
              <div className="min-w-0 flex-1">
                <p className="font-semibold truncate">{selected.name || phoneLabel(selected.number)}</p>
                <p className="text-xs text-muted-foreground font-mono">{phoneLabel(selected.number)}{selected.window_open ? ' · 24h window open' : selected.last_inbound_at ? ' · 24h window closed' : ''}</p>
              </div>
              {hasTranslation && (
                <label className="ml-auto flex shrink-0 items-center gap-1.5 text-xs text-muted-foreground">
                  <input type="checkbox" checked={translateAll} onChange={(event) => toggleTranslateAll(event.target.checked)} />
                  Translate all
                </label>
              )}
            </header>
            <div ref={scroller} className="chat-wallpaper flex-1 overflow-y-auto px-3 py-4 md:px-8 space-y-2">
              {thread.data?.has_more && (
                <div className="flex justify-center">
                  <button type="button" onClick={loadOlder} className="text-xs rounded-full bg-white/90 px-3 py-1 border">Load earlier</button>
                </div>
              )}
              {thread.isLoading && <div className="flex justify-center text-muted-foreground"><Loader2 className="h-5 w-5 animate-spin" /></div>}
              {messages.map((message, index) => {
                const key = dayKey(message.ts)
                const previous = index > 0 ? dayKey(messages[index - 1].ts) : ''
                return (
                  <div key={message._id} className="space-y-2">
                    {key && key !== previous && (
                      <div className="flex justify-center"><span className="rounded-full bg-white/80 px-3 py-1 text-[11px] text-[#54656f]">{formatDay(message.ts)}</span></div>
                    )}
                    <Bubble message={message} translateAll={translateAll} />
                  </div>
                )
              })}
            </div>
            <footer className="shrink-0 border-t bg-[#f0f2f5] px-4 py-3 text-xs text-muted-foreground">
              {SEND_ENABLED
                ? 'The send flag is on, but this build still does not deliver WhatsApp messages.'
                : 'Sending from the dashboard is turned off. Outbound messages appear when the agent posts them to the ingest API.'}
            </footer>
          </>
        )}
      </section>
    </div>
  )
}
