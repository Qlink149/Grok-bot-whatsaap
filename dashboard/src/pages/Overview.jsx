import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, FileText, MessageSquare, MessagesSquare, Mic, Send, AlertTriangle } from 'lucide-react'
import { PageHeader } from '@/components/layout/PageHeader'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { getStats } from '@/lib/api'

const CARDS = [
  { key: 'conversations', label: 'Conversations', description: 'People in the log', icon: MessagesSquare, href: '/conversations' },
  { key: 'messages', label: 'Messages', description: 'Inbound, outbound, and notes', icon: MessageSquare, href: '/conversations' },
  { key: 'inbound', label: 'Inbound', description: 'Messages from contacts', icon: Mic },
  { key: 'outbound', label: 'Outbound', description: 'Messages the agent sent', icon: Send },
  { key: 'failed', label: 'Failed', description: 'Outbound sends that failed', icon: AlertTriangle },
  { key: 'templates_used', label: 'Template sends', description: 'Outbound template messages', icon: FileText, href: '/templates' },
]

function StatCard({ label, description, icon: Icon, href, count, loading }) {
  const inner = (
    <div className="relative executive-card p-5 transition-all hover:shadow-md hover:-translate-y-0.5 duration-200">
      <div className="flex items-start justify-between">
        <div className="flex h-10 w-10 items-center justify-center rounded-lg" style={{ background: 'rgb(var(--royal-rgb) / 0.1)', color: 'var(--royal)' }}>
          <Icon className="h-5 w-5" />
        </div>
        {href && <ArrowUpRight className="h-4 w-4 text-muted-foreground" />}
      </div>
      <div className="mt-4">
        {loading ? <Skeleton className="h-8 w-16 mb-1" /> : <p className="text-3xl font-bold tracking-tight">{count ?? '—'}</p>}
        <p className="text-sm font-medium mt-1">{label}</p>
        <p className="text-xs text-muted-foreground mt-0.5">{description}</p>
      </div>
    </div>
  )
  if (href) return <Link to={href} className="block">{inner}</Link>
  return inner
}

function Growth({ data, loading }) {
  if (loading) return <div className="h-28 mt-3 rounded-lg bg-muted animate-pulse" />
  if (!data?.length) return <div className="h-24 mt-3 flex items-center justify-center text-sm text-muted-foreground">No messages in this period</div>
  const max = Math.max(...data.map((item) => item.count), 1)
  return (
    <div className="mt-4 flex items-end gap-1 h-28">
      {data.map((item) => (
        <div key={item.period} className="group relative flex-1 h-full flex items-end" title={`${item.period}: ${item.count}`}>
          <div className="w-full rounded-t-sm" style={{ height: `${Math.max((item.count / max) * 100, 6)}%`, background: 'linear-gradient(180deg, #5ED0C6, #0E7C75)' }} />
        </div>
      ))}
    </div>
  )
}

export default function Overview() {
  const [period, setPeriod] = useState('all')
  const query = useQuery({ queryKey: ['stats', period], queryFn: () => getStats(period) })
  const stats = query.data
  const delivery = stats?.delivery

  return (
    <div>
      <PageHeader
        title="Overview"
        description="WhatsApp activity stored for Clara AI. Times on the charts are India Standard Time."
        action={(
          <Select value={period} onValueChange={setPeriod}>
            <SelectTrigger className="w-36 bg-white"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All time</SelectItem>
              <SelectItem value="day">Last 24 hours</SelectItem>
              <SelectItem value="week">Last 7 days</SelectItem>
              <SelectItem value="month">Last 30 days</SelectItem>
              <SelectItem value="year">Last year</SelectItem>
            </SelectContent>
          </Select>
        )}
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {CARDS.map((card) => {
          const { key, ...rest } = card
          return <StatCard key={key} {...rest} count={stats?.[key]} loading={query.isLoading} />
        })}
      </div>
      <div className="grid gap-4 mt-4 lg:grid-cols-2">
        <div className="executive-card p-5">
          <p className="text-sm font-semibold">Message volume</p>
          <p className="text-xs text-muted-foreground">Inbound and outbound together</p>
          <Growth data={stats?.growth} loading={query.isLoading} />
        </div>
        <div className="executive-card p-5">
          <p className="text-sm font-semibold">Delivery</p>
          <p className="text-xs text-muted-foreground">Latest status known for outbound messages</p>
          {query.isLoading ? <Skeleton className="h-24 mt-4" /> : (
            <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
              <div><dt className="text-muted-foreground">Sent</dt><dd className="text-2xl font-bold">{delivery?.sent ?? 0}</dd></div>
              <div><dt className="text-muted-foreground">Delivered</dt><dd className="text-2xl font-bold">{delivery?.delivered ?? 0}</dd></div>
              <div><dt className="text-muted-foreground">Read</dt><dd className="text-2xl font-bold">{delivery?.read ?? 0}</dd></div>
              <div><dt className="text-muted-foreground">Failed</dt><dd className="text-2xl font-bold">{delivery?.failed ?? 0}</dd></div>
            </dl>
          )}
          <p className="mt-4 text-xs text-muted-foreground">{stats ? `${stats.media_messages} messages included a file, image, or voice note.` : ''}</p>
        </div>
      </div>
      {query.isError && <p className="mt-4 text-sm text-red-600">{query.error.message}</p>}
    </div>
  )
}
