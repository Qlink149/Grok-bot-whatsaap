import { Navigate } from 'react-router-dom'
import { useAuth } from '@/context/AuthContext'

export default function ProtectedRoute({ children }) {
  const { user, loading } = useAuth()
  if (loading) {
    return <div className="min-h-svh grid place-items-center text-sm text-muted-foreground">Loading Clara AI…</div>
  }
  if (!user) return <Navigate to="/login" replace />
  return children
}
