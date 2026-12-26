import { Navigate, Outlet, Route, Routes } from 'react-router-dom'

import { ProtectedRoute } from './components/ProtectedRoute'
import { Shell } from './components/Shell'
import { AuthPage } from './pages/AuthPage'
import { BillingPage } from './pages/BillingPage'
import { BookingPage } from './pages/BookingPage'
import { BookingsPage } from './pages/BookingsPage'
import { CustomersPage } from './pages/CustomersPage'
import { DemoPage } from './pages/DemoPage'
import { OverviewPage } from './pages/OverviewPage'
import { OnboardingPage } from './pages/OnboardingPage'
import { PasswordRecoveryPage } from './pages/PasswordRecoveryPage'
import { SchedulesPage } from './pages/SchedulesPage'
import { QuestionsPage } from './pages/QuestionsPage'
import { ServicesPage } from './pages/ServicesPage'
import { SettingsPage } from './pages/SettingsPage'
import { VerifyEmailPage } from './pages/VerifyEmailPage'

function DashboardLayout() {
  return <ProtectedRoute><Shell><Outlet /></Shell></ProtectedRoute>
}

export default function App() {
  return <Routes><Route path="/login" element={<AuthPage mode="login" />} /><Route path="/signup" element={<AuthPage mode="signup" />} /><Route path="/forgot-password" element={<PasswordRecoveryPage mode="forgot" />} /><Route path="/reset-password" element={<PasswordRecoveryPage mode="reset" />} /><Route path="/verify-email" element={<VerifyEmailPage />} /><Route path="/onboarding" element={<ProtectedRoute><OnboardingPage /></ProtectedRoute>} /><Route path="/demo" element={<DemoPage />} /><Route path="/dashboard" element={<DashboardLayout />}><Route index element={<OverviewPage />} /><Route path="bookings" element={<BookingsPage />} /><Route path="bookings/:bookingId" element={<BookingPage />} /><Route path="customers" element={<CustomersPage />} /><Route path="services" element={<ServicesPage />} /><Route path="questions" element={<QuestionsPage />} /><Route path="settings" element={<SettingsPage />} /><Route path="schedules" element={<SchedulesPage />} /><Route path="billing" element={<BillingPage />} /></Route><Route path="*" element={<Navigate to="/dashboard" replace />} /></Routes>
}
