import { lazy, Suspense } from 'react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'

import { ProtectedRoute } from './components/ProtectedRoute'
import { MorePage, Shell } from './components/Shell'
import { useSession } from './lib/session'
import { AuthPage } from './pages/AuthPage'
import { TodayPage } from './pages/TodayPage'

const OverviewPage = lazy(() => import('./pages/OverviewPage').then(module => ({ default: module.OverviewPage })))

const BillingPage = lazy(() => import('./pages/BillingPage').then(module => ({ default: module.BillingPage })))
const BookingPage = lazy(() => import('./pages/BookingPage').then(module => ({ default: module.BookingPage })))
const BookingsPage = lazy(() => import('./pages/BookingsPage').then(module => ({ default: module.BookingsPage })))
const ClassPage = lazy(() => import('./pages/ClassPage').then(module => ({ default: module.ClassPage })))
const CustomersPage = lazy(() => import('./pages/CustomersPage').then(module => ({ default: module.CustomersPage })))
const DemoPage = lazy(() => import('./pages/DemoPage').then(module => ({ default: module.DemoPage })))
const ClientsDetailsPage = lazy(() => import('./pages/ClientsDetailsPage').then(module => ({ default: module.ClientsDetailsPage })))
const ClientImportPage = lazy(() => import('./pages/ClientImportPage').then(module => ({ default: module.ClientImportPage })))
const MoneyPage = lazy(() => import('./pages/MoneyPage').then(module => ({ default: module.MoneyPage })))
const OnboardingPage = lazy(() => import('./pages/OnboardingPage').then(module => ({ default: module.OnboardingPage })))
const PasswordRecoveryPage = lazy(() => import('./pages/PasswordRecoveryPage').then(module => ({ default: module.PasswordRecoveryPage })))
const BlockTimePage = lazy(() => import('./components/ScheduleExceptions').then(module => ({
  default: () => <div className="mx-auto max-w-4xl"><h1>Block time</h1><module.ScheduleExceptions closuresOnly/></div>,
})))
const SchedulesPage = lazy(() => import('./pages/SchedulesPage').then(module => ({ default: module.SchedulesPage })))
const StaffHoursPage = lazy(() => import('./pages/StaffHoursPage').then(module => ({ default: module.StaffHoursPage })))
const FollowUpPage = lazy(() => import('./pages/FollowUpPage').then(module => ({ default: module.FollowUpPage })))
const PlansPage = lazy(() => import('./pages/PlansPage').then(module => ({ default: module.PlansPage })))
const PlanPage = lazy(() => import('./pages/PlansPage').then(module => ({ default: module.PlanPage })))
const InstagramPage = lazy(() => import('./pages/InstagramPage').then(module => ({ default: module.InstagramPage })))
const QuestionsPage = lazy(() => import('./pages/QuestionsPage').then(module => ({ default: module.QuestionsPage })))
const ServicesPage = lazy(() => import('./pages/ServicesPage').then(module => ({ default: module.ServicesPage })))
const SetupPage = lazy(() => import('./pages/SetupPage').then(module => ({ default: module.SetupPage })))
const SettingsPage = lazy(() => import('./pages/SettingsPage').then(module => ({ default: module.SettingsPage })))
const VerifyEmailPage = lazy(() => import('./pages/VerifyEmailPage').then(module => ({ default: module.VerifyEmailPage })))
const ShareRoute = lazy(() => import('./components/ShareRoute').then(module => ({ default: module.ShareRoute })))

function WaitForPage() {
  return <div role="status" className="p-4">Loading page…</div>
}

function DashboardLayout() {
  return <ProtectedRoute><Shell><Suspense fallback={<WaitForPage/>}><Outlet/></Suspense></Shell></ProtectedRoute>
}

function CustomerRedirect() {
  const { search, hash } = useLocation()
  return <Navigate to={{ pathname: '/dashboard/clients', search, hash }} replace/>
}

/** Hidden until this business may use the feature. */
function InstagramRoute() {
  return useSession().merchant?.instagram_dm_allowed ? <InstagramPage/> : <Navigate to="/dashboard" replace/>
}

export default function App() {
  return <Suspense fallback={<WaitForPage/>}><Routes>
    <Route path="/login" element={<AuthPage mode="login"/>}/>
    <Route path="/signup" element={<AuthPage mode="signup"/>}/>
    <Route path="/forgot-password" element={<PasswordRecoveryPage mode="forgot"/>}/>
    <Route path="/reset-password" element={<PasswordRecoveryPage mode="reset"/>}/>
    <Route path="/verify-email" element={<VerifyEmailPage/>}/>
    <Route path="/onboarding" element={<ProtectedRoute><OnboardingPage/></ProtectedRoute>}/>
    <Route path="/demo" element={<DemoPage/>}/>
    <Route path="/dashboard" element={<DashboardLayout/>}>
      <Route index element={<TodayPage/>}/>
      <Route path="agenda" element={<OverviewPage/>}/>
      <Route path="bookings" element={<BookingsPage/>}/>
      <Route path="bookings/:bookingId" element={<BookingPage/>}/>
      <Route path="classes/:scheduleId/:date" element={<ClassPage/>}/>
      <Route path="customers" element={<CustomerRedirect/>}/>
      <Route path="clients" element={<CustomersPage/>}/>
      <Route path="clients/import" element={<ClientImportPage/>}/>
      <Route path="clients/:clientId" element={<ClientsDetailsPage/>}/>
      <Route path="more" element={<MorePage/>}/>
      <Route path="money" element={<MoneyPage/>}/>
      <Route path="services" element={<ServicesPage/>}/>
      <Route path="follow-up" element={<FollowUpPage/>}/>
      <Route path="plans" element={<PlansPage/>}/>
      <Route path="plans/:planId" element={<PlanPage/>}/>
      <Route path="instagram" element={<InstagramRoute/>}/>
      <Route path="questions" element={<QuestionsPage/>}/>
      <Route path="setup" element={<SetupPage/>}/>
      <Route path="settings" element={<SettingsPage/>}/>
      <Route path="block-time" element={<BlockTimePage/>}/>
      <Route path="staff-hours" element={<StaffHoursPage/>}/>
      <Route path="schedules" element={<SchedulesPage/>}/>
      <Route path="share" element={<ShareRoute/>}/>
      <Route path="billing" element={<BillingPage/>}/>
    </Route>
    <Route path="*" element={<Navigate to="/dashboard" replace/>}/>
  </Routes></Suspense>
}
