import { BrowserRouter, Routes, Route, Outlet } from 'react-router-dom'
import { Toaster } from 'sonner'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { TooltipProvider } from '@/components/ui/tooltip'
import { Layout } from '@/components/layout/Layout'
import ProtectedRoute from '@/components/ProtectedRoute'
import { AuthProvider } from '@/context/AuthContext'
import Overview from '@/pages/Overview'
import ConversationsPage from '@/pages/conversations/ConversationsPage'
import ContactsPage from '@/pages/contacts/ContactsPage'
import TemplatesPage from '@/pages/templates/TemplatesPage'
import LoginPage from '@/pages/LoginPage'
import NotFoundPage from '@/pages/NotFoundPage'

const queryClient = new QueryClient()

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <TooltipProvider>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route element={<ProtectedRoute><Layout><Outlet /></Layout></ProtectedRoute>}>
                <Route path="/" element={<Overview />} />
                <Route path="/conversations" element={<ConversationsPage />} />
                <Route path="/contacts" element={<ContactsPage />} />
                <Route path="/templates" element={<TemplatesPage />} />
                <Route path="*" element={<NotFoundPage />} />
              </Route>
            </Routes>
          </TooltipProvider>
          <Toaster position="top-right" richColors closeButton />
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
