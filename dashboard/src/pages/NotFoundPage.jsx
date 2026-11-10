import { Link } from 'react-router-dom'

export default function NotFoundPage() {
  return (
    <div className="executive-card p-10 text-center">
      <h1 className="text-2xl font-bold font-display">That page is not in Clara AI</h1>
      <p className="mt-2 text-sm text-muted-foreground">The inbox, contacts, templates, and overview are the pages that exist.</p>
      <Link to="/" className="inline-flex mt-6 text-sm font-semibold" style={{ color: 'var(--royal)' }}>Back to overview</Link>
    </div>
  )
}
