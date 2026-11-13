import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { login } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { Input } from '@/components/ui/input'
import { toast } from 'sonner'
import { Eye, EyeOff, Loader2 } from 'lucide-react'

const BRAND_PANEL = `
  radial-gradient(ellipse 66% 56% at 92% 6%, rgba(94,208,198,0.55) 0%, rgba(20,158,152,0.35) 32%, transparent 70%),
  radial-gradient(ellipse 64% 54% at 18% 80%, rgba(14,124,117,0.55) 0%, transparent 70%),
  linear-gradient(160deg, #071617 0%, #0E2426 48%, #0A3A3C 100%)
`

export default function LoginPage() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()
  const { refresh } = useAuth()

  async function handleSubmit(event) {
    event.preventDefault()
    setLoading(true)
    try {
      await login({ username, password })
      await refresh()
      toast.success('Signed in')
      navigate('/')
    } catch (err) {
      toast.error(err.message || 'Login failed')
      setLoading(false)
    }
  }

  return (
    <div className="min-h-svh overflow-y-auto grid grid-cols-1 md:grid-cols-2">
      <div className="hidden md:flex flex-col justify-between text-white p-12 lg:p-20 relative overflow-hidden" style={{ background: BRAND_PANEL }}>
        <div className="relative z-10 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl font-bold" style={{ background: 'linear-gradient(135deg, #5ED0C6, #0E7C75)' }}>C</div>
          <span className="text-xl font-bold tracking-tight">Clara AI</span>
        </div>
        <div className="relative z-10">
          <h2 className="text-4xl lg:text-5xl font-bold tracking-tight mb-4 font-display">WhatsApp, with a real inbox.</h2>
          <p className="text-lg text-white/70 max-w-md">Every message the agent sends or receives, with images, voice notes, documents, and delivery status.</p>
        </div>
      </div>
      <div className="relative flex items-center justify-center p-8 lg:p-12" style={{ background: 'var(--bg)' }}>
        <div className="relative w-full max-w-[400px] space-y-8">
          <div className="flex md:hidden items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl text-white font-bold" style={{ background: 'linear-gradient(135deg, #5ED0C6, #0E7C75)' }}>C</div>
            <span className="text-lg font-bold" style={{ color: 'var(--text)' }}>Clara AI</span>
          </div>
          <div className="space-y-2">
            <span className="inline-flex rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-[0.20em]" style={{ background: 'rgb(var(--royal-rgb) / 0.08)', border: '1px solid rgb(var(--royal-rgb) / 0.14)', color: 'var(--royal)' }}>Dashboard</span>
            <h1 className="text-3xl font-bold tracking-tight font-display" style={{ color: 'var(--text)' }}>Welcome back</h1>
            <p className="text-muted-foreground">Sign in with the super-admin account from the server environment.</p>
          </div>
          <form onSubmit={handleSubmit} className="space-y-6">
            <div className="space-y-4">
              <div className="space-y-2">
                <label className="text-sm font-medium" htmlFor="username">Username</label>
                <Input id="username" value={username} onChange={(event) => setUsername(event.target.value)} required className="login-input h-11 rounded-xl" autoComplete="username" />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium" htmlFor="password">Password</label>
                <div className="relative">
                  <Input id="password" type={showPassword ? 'text' : 'password'} value={password} onChange={(event) => setPassword(event.target.value)} required className="login-input h-11 rounded-xl pr-10" autoComplete="current-password" />
                  <button type="button" onClick={() => setShowPassword((value) => !value)} className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground" aria-label={showPassword ? 'Hide password' : 'Show password'}>
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>
            </div>
            <button type="submit" disabled={loading} className="login-btn h-12 w-full rounded-xl text-sm font-semibold text-white disabled:opacity-60" style={{ background: 'linear-gradient(135deg, #149E98 0%, #0E7C75 55%, #0A3A3C 100%)' }}>
              {loading ? <span className="inline-flex items-center justify-center gap-2"><Loader2 className="h-4 w-4 animate-spin" /> Signing in...</span> : 'Sign in'}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
