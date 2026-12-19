import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { MotionConfig } from './components/MotionPrimitives'
import { PageSkeleton } from './components/Skeletons'
import AuthPage from './features/auth/AuthPage'
import { AuthProvider } from './features/auth/AuthProvider'
import { useAuth } from './features/auth/useAuth'
import Workspace from './features/workspace/Workspace'

const AnalyticsPage = lazy(() => import('./features/analytics/AnalyticsPage'))
const DashboardPage = lazy(() => import('./features/dashboard/DashboardPage'))
const ExpensesPage = lazy(() => import('./features/expenses/ExpensesPage'))
const IntelligenceRadarPage = lazy(() => import('./features/intelligence/IntelligenceRadarPage'))
const RecommendationsPage = lazy(() => import('./features/intelligence/RecommendationsPage'))
const SalesPage = lazy(() => import('./features/sales/SalesPage'))
const MenuPage = lazy(() => import('./features/menu/MenuPage'))
const MenuItemDetailPage = lazy(() => import('./features/menu/MenuItemDetailPage'))
const IngredientsPage = lazy(() => import('./features/menu/IngredientsPage'))
const InventoryPage = lazy(() => import('./features/inventory/InventoryPage'))
const OrdersPage = lazy(() => import('./features/orders/OrdersPage'))
const OrderDetailPage = lazy(() => import('./features/orders/OrderDetailPage'))
const PurchasesPage = lazy(() => import('./features/procurement/PurchasesPage'))
const SuppliersPage = lazy(() => import('./features/procurement/SuppliersPage'))
const WastePage = lazy(() => import('./features/waste/WastePage'))
const RestaurantsPage = lazy(() => import('./features/workspace/RestaurantsPage'))
const RestaurantDetailPage = lazy(() => import('./features/workspace/RestaurantDetailPage'))
const BranchesPage = lazy(() => import('./features/workspace/BranchesPage'))
const BranchDetailPage = lazy(() => import('./features/workspace/BranchDetailPage'))
const ProfilePage = lazy(() =>
  import('./features/administration/SecondaryPages').then((m) => ({ default: m.ProfilePage })),
)
const SettingsPage = lazy(() =>
  import('./features/administration/SecondaryPages').then((m) => ({ default: m.SettingsPage })),
)
const UsersPage = lazy(() =>
  import('./features/administration/SecondaryPages').then((m) => ({ default: m.UsersPage })),
)
const NotificationsPage = lazy(() =>
  import('./features/administration/SecondaryPages').then((m) => ({
    default: m.NotificationsPage,
  })),
)

export function ApplicationRoutes() {
  const { token, initializing } = useAuth()

  if (initializing && !token) {
    return <PageSkeleton label="Restoring session..." />
  }

  if (!token) {
    return <AuthPage />
  }

  return (
    <Suspense fallback={<PageSkeleton label="Loading page..." />}>
      <Routes>
        <Route element={<Workspace />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="restaurants" element={<RestaurantsPage />} />
          <Route path="restaurants/:restaurantId" element={<RestaurantDetailPage />} />
          <Route path="branches" element={<BranchesPage />} />
          <Route path="branches/:branchId" element={<BranchDetailPage />} />
          <Route path="menu" element={<MenuPage />} />
          <Route path="menu-categories" element={<Navigate to="/menu" replace />} />
          <Route path="menu-items/:menuItemId" element={<MenuItemDetailPage />} />
          <Route path="ingredients" element={<IngredientsPage />} />
          <Route path="orders" element={<OrdersPage />} />
          <Route path="orders/:orderId" element={<OrderDetailPage />} />
          <Route path="sales" element={<SalesPage />} />
          <Route path="data" element={<SalesPage initialTab="import" />} />
          <Route path="inventory" element={<InventoryPage />} />
          <Route path="suppliers" element={<SuppliersPage />} />
          <Route path="purchases" element={<PurchasesPage />} />
          <Route path="waste" element={<WastePage />} />
          <Route path="expenses" element={<ExpensesPage />} />
          <Route path="analytics" element={<AnalyticsPage />} />
          <Route path="menu-profitability" element={<AnalyticsPage initialTab="profitability" />} />
          <Route path="forecasts" element={<AnalyticsPage initialTab="forecasting" />} />
          <Route path="demand" element={<Navigate to="/forecasts" replace />} />
          <Route path="ingredient-planner" element={<AnalyticsPage initialTab="ingredients" />} />
          <Route path="ai-insights" element={<IntelligenceRadarPage />} />
          <Route path="copilot" element={<Navigate to="/dashboard" replace />} />
          <Route path="recommendations" element={<RecommendationsPage />} />
          <Route path="reports" element={<AnalyticsPage initialTab="reports" />} />
          <Route path="users" element={<UsersPage />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Route>
      </Routes>
    </Suspense>
  )
}

function App() {
  return (
    <MotionConfig>
      <AuthProvider>
        <ApplicationRoutes />
      </AuthProvider>
    </MotionConfig>
  )
}

export default App
