import { useLocation } from 'react-router-dom'
import { SidebarProvider, useSidebar } from '@/components/ui/sidebar'
import { AppSidebar } from './AppSidebar'
import { Menu } from 'lucide-react'
import { cn } from '@/lib/utils'

function MobileHeader() {
  const { toggleSidebar, isMobile } = useSidebar()
  if (!isMobile) return null
  return (
    <div className="relative shrink-0 bg-white/95 border-b border-[rgba(14,36,38,0.09)]">
      <div className="absolute left-0 right-0 top-0 h-[2px]" style={{ background: 'linear-gradient(90deg, rgba(14,124,117,0.9), rgba(94,208,198,0.4), transparent)' }} />
      <div className="flex items-center gap-3 px-4 h-14">
        <button type="button" className="brand-button-ghost flex h-8 w-8 items-center justify-center p-0" onClick={toggleSidebar}>
          <Menu className="h-5 w-5" />
        </button>
        <span className="text-sm font-bold" style={{ color: 'var(--text)' }}>Clara AI</span>
      </div>
    </div>
  )
}

export function Layout({ children }) {
  const path = useLocation().pathname
  const fullBleed = path.startsWith('/conversations')
  return (
    <div className="executive-shell min-h-screen">
      <div className="exec-blob-mid" />
      <SidebarProvider defaultOpen className="relative z-10 h-svh max-h-svh overflow-hidden" style={{ '--sidebar-width-icon': '4.5rem' }}>
        <AppSidebar />
        <main className="flex flex-1 flex-col min-w-0 min-h-0 overflow-hidden">
          <MobileHeader />
          <div className={cn('flex flex-1 flex-col min-h-0 min-w-0 basis-0', fullBleed ? 'overflow-hidden p-0' : 'overflow-y-auto p-4 md:p-8')}>
            {children}
          </div>
        </main>
      </SidebarProvider>
    </div>
  )
}
