import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { LoadingState } from './components/ui'
import AuthPage from './features/auth/AuthPage'
import { AuthProvider } from './features/auth/AuthProvider'
import { useAuth } from './features/auth/useAuth'
import DevelopmentPage from './features/development/DevelopmentPage'
import Workspace from './features/workspace/Workspace'

const AnalyticsPage = lazy(() => import('./features/analytics/AnalyticsPage'))
const CopilotPage = lazy(() => import('./features/copilot/CopilotPage'))
const DashboardPage = lazy(() => import('./features/dashboard/DashboardPage'))
const DemandForecastPage = lazy(() => import('./features/demand/DemandForecastPage'))
const ExpensesPage = lazy(() => import('./features/expenses/ExpensesPage'))
const ImportPage = lazy(() => import('./features/sales/ImportPage'))
const IntelligenceRadarPage = lazy(() => import('./features/intelligence/IntelligenceRadarPage'))
const RecommendationsPage = lazy(() => import('./features/intelligence/RecommendationsPage'))
const ReportsPage = lazy(() => import('./features/reports/ReportsPage'))
const SalesPage = lazy(() => import('./features/sales/SalesPage'))
const MenuPage = lazy(() => import('./features/menu/MenuPage'))
const MenuCategoriesPage = lazy(() => import('./features/menu/MenuCategoriesPage'))
const MenuItemDetailPage = lazy(() => import('./features/menu/MenuItemDetailPage'))
const RecipesPage = lazy(() => import('./features/menu/RecipesPage'))
const IngredientsPage = lazy(() => import('./features/menu/IngredientsPage'))
const InventoryPage = lazy(() => import('./features/inventory/InventoryPage'))
const MenuProfitabilityPage = lazy(() => import('./features/menu/MenuProfitabilityPage'))
const OrdersPage = lazy(() => import('./features/orders/OrdersPage'))
const OrderDetailPage = lazy(() => import('./features/orders/OrderDetailPage'))
const PurchasesPage = lazy(() => import('./features/procurement/PurchasesPage'))
const SuppliersPage = lazy(() => import('./features/procurement/SuppliersPage'))
const WastePage = lazy(() => import('./features/waste/WastePage'))
const RestaurantsPage = lazy(() => import('./features/workspace/RestaurantsPage'))
const RestaurantDetailPage = lazy(() => import('./features/workspace/RestaurantDetailPage'))
const BranchesPage = lazy(() => import('./features/workspace/BranchesPage'))
const BranchDetailPage = lazy(() => import('./features/workspace/BranchDetailPage'))

export function ApplicationRoutes() {
  const { token } = useAuth()

  if (!token) {
    return <AuthPage />
  }

  return (
    <Suspense fallback={<LoadingState label="Loading page..." />}>
      <Routes>
        <Route element={<Workspace />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="restaurants" element={<RestaurantsPage />} />
          <Route path="restaurants/:restaurantId" element={<RestaurantDetailPage />} />
          <Route path="branches" element={<BranchesPage />} />
          <Route path="branches/:branchId" element={<BranchDetailPage />} />
          <Route path="menu" element={<MenuPage />} />
          <Route path="menu-categories" element={<MenuCategoriesPage />} />
          <Route path="menu-items/:menuItemId" element={<MenuItemDetailPage />} />
          <Route path="recipes" element={<RecipesPage />} />
          <Route path="ingredients" element={<IngredientsPage />} />
          <Route path="orders" element={<OrdersPage />} />
          <Route path="orders/:orderId" element={<OrderDetailPage />} />
          <Route path="sales" element={<SalesPage />} />
          <Route path="data" element={<ImportPage />} />
          <Route path="inventory" element={<InventoryPage />} />
          <Route path="suppliers" element={<SuppliersPage />} />
          <Route path="purchases" element={<PurchasesPage />} />
          <Route path="waste" element={<WastePage />} />
          <Route path="expenses" element={<ExpensesPage />} />
          <Route path="analytics" element={<AnalyticsPage />} />
          <Route path="menu-profitability" element={<MenuProfitabilityPage />} />
          <Route path="forecasts" element={<DemandForecastPage />} />
          <Route path="demand" element={<Navigate to="/forecasts" replace />} />
          <Route path="ingredient-planner" element={<MenuPage />} />
          <Route path="ai-insights" element={<IntelligenceRadarPage />} />
          <Route path="copilot" element={<CopilotPage />} />
          <Route path="recommendations" element={<RecommendationsPage />} />
          <Route path="reports" element={<ReportsPage />} />
          <Route
            path="users"
            element={
              <DevelopmentPage
                description="Manage authorized users and restaurant memberships."
                section="Administration"
                title="Users"
              />
            }
          />
          <Route
            path="notifications"
            element={
              <DevelopmentPage
                description="Review important account and restaurant activity notifications."
                section="Administration"
                title="Notifications"
              />
            }
          />
          <Route
            path="settings"
            element={
              <DevelopmentPage
                description="Configure restaurant preferences and workspace behavior."
                section="Administration"
                title="Settings"
              />
            }
          />
          <Route
            path="profile"
            element={
              <DevelopmentPage
                description="Review and manage your personal account details."
                section="Administration"
                title="Profile"
              />
            }
          />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Route>
      </Routes>
    </Suspense>
  )
}

function App() {
  return (
    <AuthProvider>
      <ApplicationRoutes />
    </AuthProvider>
  )
}

export default App
