import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { PageHeader } from '@/components/layout/PageHeader'
import { Input } from '@/components/ui/input'
import { listContacts, updateContact } from '@/lib/api'
import { formatStamp, phoneLabel } from '@/lib/format'

export default function ContactsPage() {
  const [q, setQ] = useState('')
  const [draft, setDraft] = useState(null)
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['contacts', q],
    queryFn: () => listContacts({ q, limit: 100 }),
  })

  async function save(event) {
    event.preventDefault()
    try {
      await updateContact(draft.number, { display_name: draft.display_name, notes: draft.notes })
      toast.success('Contact saved')
      setDraft(null)
      queryClient.invalidateQueries({ queryKey: ['contacts'] })
      queryClient.invalidateQueries({ queryKey: ['conversations'] })
    } catch (err) {
      toast.error(err.message || 'Could not save')
    }
  }

  const contacts = query.data?.results || []

  return (
    <div>
      <PageHeader title="Contacts" description="Names come from WhatsApp profiles and the agent log. A display name you set here wins." />
      <div className="mb-4 max-w-sm">
        <Input value={q} onChange={(event) => setQ(event.target.value)} placeholder="Search name or number" className="bg-white" />
      </div>
      <div className="grid gap-4 lg:grid-cols-[1.4fr_0.8fr]">
        <div className="executive-card overflow-hidden">
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase tracking-wide text-muted-foreground">
              <tr className="border-b">
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Number</th>
                <th className="px-4 py-3 font-medium">Messages</th>
                <th className="px-4 py-3 font-medium">Last</th>
              </tr>
            </thead>
            <tbody>
              {contacts.map((contact) => (
                <tr key={contact.number} className="border-b last:border-0 hover:bg-white/60 cursor-pointer" onClick={() => setDraft({ number: contact.number, display_name: contact.display_name || contact.profile_name || '', notes: contact.notes || '' })}>
                  <td className="px-4 py-3 font-medium">{contact.name}</td>
                  <td className="px-4 py-3 font-mono text-xs">{phoneLabel(contact.number)}</td>
                  <td className="px-4 py-3">{contact.message_count}</td>
                  <td className="px-4 py-3 text-muted-foreground">{formatStamp(contact.last_message_at)}</td>
                </tr>
              ))}
              {!query.isLoading && contacts.length === 0 && (
                <tr><td colSpan={4} className="px-4 py-10 text-center text-muted-foreground">No contacts yet. Import a log or wait for the webhook.</td></tr>
              )}
            </tbody>
          </table>
        </div>
        <div className="executive-card p-5">
          {draft ? (
            <form onSubmit={save} className="space-y-3">
              <p className="text-sm font-semibold">{phoneLabel(draft.number)}</p>
              <label className="block text-xs text-muted-foreground">Display name
                <Input className="mt-1 bg-white" value={draft.display_name} onChange={(event) => setDraft({ ...draft, display_name: event.target.value })} />
              </label>
              <label className="block text-xs text-muted-foreground">Notes
                <textarea className="mt-1 w-full min-h-28 rounded-xl border bg-white px-3 py-2 text-sm" value={draft.notes} onChange={(event) => setDraft({ ...draft, notes: event.target.value })} />
              </label>
              <div className="flex gap-2">
                <button type="submit" className="rounded-xl px-3 py-2 text-sm font-semibold text-white" style={{ background: 'var(--royal)' }}>Save</button>
                <Link className="rounded-xl px-3 py-2 text-sm border" to={`/conversations?number=${encodeURIComponent(draft.number)}`}>Open chat</Link>
              </div>
            </form>
          ) : (
            <p className="text-sm text-muted-foreground">Select a contact to rename them or leave a note for the team.</p>
          )}
        </div>
      </div>
    </div>
  )
}
