import { useQuery } from '@tanstack/react-query'
import { PageHeader } from '@/components/layout/PageHeader'
import { listTemplates } from '@/lib/api'
import { formatStamp } from '@/lib/format'

export default function TemplatesPage() {
  const query = useQuery({ queryKey: ['templates'], queryFn: listTemplates })
  const templates = query.data?.templates || []

  return (
    <div>
      <PageHeader
        title="Templates"
        description="Templates are recorded from outbound sends. This dashboard does not submit templates to Gupshup or Meta."
      />
      {query.isLoading && <p className="text-sm text-muted-foreground">Loading templates…</p>}
      {!query.isLoading && templates.length === 0 && (
        <div className="executive-card p-8 text-sm text-muted-foreground">No template sends have been stored yet.</div>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        {templates.map((template) => (
          <article key={template.name} className="executive-card p-5">
            <div className="flex items-start justify-between gap-3">
              <h2 className="font-semibold">{template.name}</h2>
              <span className="text-xs text-muted-foreground">{template.count} send{template.count === 1 ? '' : 's'}</span>
            </div>
            <p className="mt-1 text-xs text-muted-foreground">Last used {formatStamp(template.last_used)}</p>
            {template.sample_params?.length > 0 && (
              <p className="mt-3 text-xs"><span className="text-muted-foreground">Sample params: </span>{template.sample_params.join(' · ')}</p>
            )}
            {template.sample_text && (
              <pre className="mt-3 whitespace-pre-wrap text-sm leading-relaxed rounded-xl bg-white/80 p-3 border">{template.sample_text}</pre>
            )}
          </article>
        ))}
      </div>
    </div>
  )
}
