import { NavLink, useLocation } from 'react-router-dom'
import {
  Sidebar,
  SidebarContent,
  SidebarHeader,
  SidebarFooter,
  useSidebar,
} from '@/components/ui/sidebar'
import { cn } from '@/lib/utils'
import {
  LayoutDashboard,
  MessagesSquare,
  ContactRound,
  PanelsTopLeft,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  LogOut,
} from 'lucide-react'
import { useAuth } from '@/context/AuthContext'

const navItems = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, exact: true },
  { to: '/conversations', label: 'Conversations', icon: MessagesSquare },
  { to: '/contacts', label: 'Contacts', icon: ContactRound },
  { to: '/templates', label: 'Templates', icon: PanelsTopLeft },
]

function NavItem({ to, label, icon: Icon, exact }) {
  const location = useLocation()
  const { state } = useSidebar()
  const collapsed = state === 'collapsed'
  const isActive = exact ? location.pathname === to : location.pathname.startsWith(to)

  return (
    <NavLink
      to={to}
      title={collapsed ? label : undefined}
      className={cn(
        'group flex items-center gap-3 rounded-lg text-sm font-medium transition-all duration-150',
        collapsed
          ? 'justify-center px-0 py-1 bg-transparent hover:bg-transparent border-transparent'
          : cn('px-3 py-2.5', isActive ? 'nav-link-active' : 'nav-link-idle')
      )}
    >
      {collapsed ? (
        <span className={cn(
          'flex h-10 w-10 items-center justify-center rounded-xl transition-colors',
          isActive ? 'nav-link-active' : 'nav-link-idle hover:bg-[rgba(14,36,38,0.055)]'
        )}>
          <Icon className="nav-icon h-5 w-5 shrink-0" />
        </span>
      ) : (
        <>
          <Icon className="nav-icon h-4 w-4 shrink-0" />
          <span>{label}</span>
        </>
      )}
    </NavLink>
  )
}

export function AppSidebar() {
  const { toggleSidebar, state } = useSidebar()
  const collapsed = state === 'collapsed'
  const { logout } = useAuth()

  return (
    <Sidebar collapsible="icon" className="border-r-0 relative">
      <div
        className="absolute left-0 right-0 top-0 h-[2px] z-10"
        style={{ background: 'linear-gradient(90deg, rgba(14,124,117,0.9) 0%, rgba(94,208,198,0.45) 52%, transparent 100%)' }}
      />
      <SidebarHeader className={cn('pt-5 pb-5 relative', collapsed ? 'px-0 flex items-center justify-center' : 'px-4')}>
        <div className={cn('flex items-center gap-3', collapsed && 'justify-center')}>
          <div
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-white font-bold"
            style={{ background: 'linear-gradient(135deg, #5ED0C6 0%, #0E7C75 55%, #0A3A3C 100%)' }}
          >
            C
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <p className="text-sm font-bold leading-none" style={{ color: 'var(--text)' }}>Clara AI</p>
              <p className="text-[11px] mt-1 leading-none text-muted-foreground">WhatsApp</p>
            </div>
          )}
        </div>
      </SidebarHeader>
      <SidebarContent className={collapsed ? 'px-2' : 'px-3'}>
        {!collapsed && (
          <p className="px-3 mb-2 text-[10px] font-semibold uppercase tracking-widest text-muted-foreground">Inbox</p>
        )}
        <div className="space-y-0.5">
          {navItems.map((item) => <NavItem key={item.to} {...item} />)}
        </div>
      </SidebarContent>
      <SidebarFooter className={cn('py-4 space-y-3', collapsed ? 'px-2' : 'px-4')}>
        {!collapsed ? (
          <div
            className="flex items-center gap-3 rounded-lg px-3 py-2.5"
            style={{ background: 'rgb(var(--royal-rgb) / 0.06)', border: '1px solid rgb(var(--royal-rgb) / 0.12)' }}
          >
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full" style={{ background: 'rgb(var(--violet-rgb) / 0.12)' }}>
              <ShieldCheck className="h-3.5 w-3.5" style={{ color: 'var(--violet)' }} />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-medium leading-none" style={{ color: 'var(--text)' }}>Super admin</p>
              <p className="text-[11px] mt-1 leading-none text-muted-foreground">Env login</p>
            </div>
          </div>
        ) : (
          <div className="flex justify-center" title="Super admin">
            <div className="flex h-8 w-8 items-center justify-center rounded-full" style={{ background: 'rgb(var(--violet-rgb) / 0.12)' }}>
              <ShieldCheck className="h-3.5 w-3.5" style={{ color: 'var(--violet)' }} />
            </div>
          </div>
        )}
        <button
          type="button"
          onClick={toggleSidebar}
          className={cn('brand-button-ghost w-full', collapsed && 'justify-center px-0')}
        >
          {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <><PanelLeftClose className="h-4 w-4" /> Collapse</>}
        </button>
        <button
          type="button"
          onClick={() => logout().finally(() => { window.location.href = '/login' })}
          className={cn('brand-button-ghost w-full text-muted-foreground', collapsed && 'justify-center px-0')}
        >
          {collapsed ? <LogOut className="h-4 w-4" /> : <><LogOut className="h-4 w-4" /> Sign out</>}
        </button>
      </SidebarFooter>
    </Sidebar>
  )
}
