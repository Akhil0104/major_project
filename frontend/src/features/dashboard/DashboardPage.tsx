import axios from 'axios'
import {
  ArrowDownRight,
  ArrowUpRight,
  BarChart3,
  ClipboardList,
  CookingPot,
  DollarSign,
  FileText,
  Package,
  Plus,
  RefreshCw,
  ShoppingBag,
  Trash2,
  Utensils,
  type LucideIcon,
} from 'lucide-react'
import { lazy, Suspense, useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/client'
import { getExpenseSummary } from '../../api/expensesApi'
import { getBranchInventory } from '../../api/inventoryApi'
import {
  getIngredientPlan,
  getIngredients,
  getMenuProfitability,
  getWasteSummary,
} from '../../api/intelligenceApi'
import { getOrders, getOrderSummary } from '../../api/ordersApi'
import { getSalesSummary } from '../../api/salesApi'
import type {
  BranchStockSummary,
  ExpenseSummary,
  Ingredient,
  IngredientPlan,
  MenuProfitability,
  Order,
  OrderSummary,
  SalesSummary,
  WasteSummary,
} from '../../api/types'
import {
  EmptyState,
  ErrorState,
  PageHeader,
  SecondaryButton,
  StatCard,
  StatusBadge,
} from '../../components/ui'
import {
  ChartSkeleton,
  TableSkeleton,
} from '../../components/Skeletons'
import { StaggerContainer, StaggerItem } from '../../components/MotionPrimitives'
import { dashboardDateRanges } from '../shared/dateRange'
import DashboardInsights from './components/DashboardInsights'
import { useWorkspace } from '../workspace/useWorkspace'
import { ROLE_META } from '../workspace/roleAccess'

const RevenueComparisonChart = lazy(() =>
  import('./components/DashboardCharts').then((module) => ({
    default: module.RevenueComparisonChart,
  })),
)
const TopSellingItemsChart = lazy(() =>
  import('./components/DashboardCharts').then((module) => ({
    default: module.TopSellingItemsChart,
  })),
)
const BiDashboardSection = lazy(() => import('./components/BiDashboardSection'))

type Resource<T> = {
  data: T | null
  error: string | null
  unavailable?: boolean
}

type DashboardSnapshot = {
  sales: Resource<SalesSummary>
  previousSales: Resource<SalesSummary>
  orderSummary: Resource<OrderSummary>
  recentOrders: Resource<Order[]>
  profitability: Resource<MenuProfitability>
  waste: Resource<WasteSummary>
  ingredients: Resource<Ingredient[]>
  plan: Resource<IngredientPlan>
  branchInventory: BranchStockSummary | null
  expenseSummary: ExpenseSummary | null
}

async function loadResource<T>(request: Promise<T>): Promise<Resource<T>> {
  try {
    return { data: await request, error: null }
  } catch (requestError) {
    return { data: null, error: getApiErrorMessage(requestError) }
  }
}

async function loadIngredientPlan(restaurantId: string): Promise<Resource<IngredientPlan>> {
  try {
    return { data: await getIngredientPlan(restaurantId), error: null }
  } catch (requestError) {
    if (axios.isAxiosError(requestError) && requestError.response?.status === 409) {
      return { data: null, error: null, unavailable: true }
    }
    return { data: null, error: getApiErrorMessage(requestError) }
  }
}

function formatCurrency(currency: string, value: string) {
  return `${currency} ${Number(value).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

function formatQuantity(value: string) {
  return Number(value).toLocaleString(undefined, { maximumFractionDigits: 4 })
}

function Panel({
  title,
  description,
  action,
  children,
}: {
  title: string
  description?: string
  action?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="min-w-0 rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card sm:p-6">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h4 className="font-semibold text-bm-text">{title}</h4>
          {description && <p className="mt-1 text-xs leading-5 text-bm-muted">{description}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  )
}

function UnavailableKpi({ value, reason }: { value: string; reason: string }) {
  return (
    <>
      <span className="text-slate-400">{value}</span>
      <span className="sr-only">. {reason}</span>
    </>
  )
}

function revenueComparison(
  current: Resource<SalesSummary> | undefined,
  previous: Resource<SalesSummary> | undefined,
  loading: boolean,
) {
  if (loading) {
    return <span className="text-bm-muted">Comparing with previous period...</span>
  }
  if (!current?.data || current.error) {
    return <span className="text-bm-muted">Comparison unavailable</span>
  }
  if (!previous?.data || previous.error) {
    return <span className="text-bm-muted">Previous-period comparison unavailable</span>
  }

  const currentRevenue = Number(current.data.revenue)
  const previousRevenue = Number(previous.data.revenue)
  if (previousRevenue === 0) {
    return (
      <span className="text-bm-muted">
        {currentRevenue === 0
          ? 'No revenue recorded in either period'
          : 'No previous-period revenue to calculate a percentage'}
      </span>
    )
  }

  const change = ((currentRevenue - previousRevenue) / previousRevenue) * 100
  const TrendIcon = change >= 0 ? ArrowUpRight : ArrowDownRight
  const tone = change > 0 ? 'text-bm-success' : change < 0 ? 'text-bm-critical' : 'text-bm-muted'
  return (
    <span className={`inline-flex items-center gap-1 font-medium ${tone}`}>
      <TrendIcon aria-hidden="true" size={14} />
      {Math.abs(change).toFixed(1)}% vs previous period
    </span>
  )
}

function DashboardPage() {
  const { restaurant, selectedBranch, dateRangePreset } = useWorkspace()
  const branchId = selectedBranch?.id
  const [refreshVersion, setRefreshVersion] = useState(0)
  const [snapshot, setSnapshot] = useState<{ key: string; data: DashboardSnapshot } | null>(null)
  const { current, previous } = dashboardDateRanges(dateRangePreset)
  const requestKey = [
    restaurant.id,
    branchId ?? 'all',
    current.startDate,
    current.endDate,
    previous.startDate,
    previous.endDate,
    refreshVersion,
  ].join(':')

  useEffect(() => {
    let active = true

    Promise.all([
      loadResource(
        getSalesSummary(restaurant.id, current.startDate, current.endDate, branchId),
      ),
      loadResource(
        getSalesSummary(restaurant.id, previous.startDate, previous.endDate, branchId),
      ),
      loadResource(
        getOrderSummary(restaurant.id, current.startDate, current.endDate, branchId),
      ),
      loadResource(getOrders(restaurant.id, { branch_id: branchId, limit: 5 })),
      loadResource(
        branchId
          ? getMenuProfitability(restaurant.id, current.startDate, current.endDate, {
            branch_id: branchId,
          })
          : getMenuProfitability(restaurant.id, current.startDate, current.endDate),
      ),
      loadResource(getWasteSummary(restaurant.id, current.startDate, current.endDate, branchId)),
      loadResource(getIngredients(restaurant.id)),
      loadIngredientPlan(restaurant.id),
      getBranchInventory(restaurant.id, { branch_id: branchId, low_stock_only: true }).catch(
        () => null,
      ),
      getExpenseSummary(restaurant.id, current.startDate, current.endDate, branchId).catch(
        () => null,
      ),
    ]).then(
      ([
        sales,
        previousSales,
        orderSummary,
        recentOrders,
        profitability,
        waste,
        ingredients,
        plan,
        branchInventory,
        expenseSummary,
      ]) => {
        if (active) {
          setSnapshot({
            key: requestKey,
            data: {
              sales,
              previousSales,
              orderSummary,
              recentOrders,
              profitability,
              waste,
              ingredients,
              plan,
              branchInventory,
              expenseSummary,
            },
          })
        }
      },
    )

    return () => {
      active = false
    }
  }, [
    branchId,
    current.endDate,
    current.startDate,
    previous.endDate,
    previous.startDate,
    refreshVersion,
    requestKey,
    restaurant.id,
  ])

  const data = snapshot?.key === requestKey ? snapshot.data : null
  const loading = data === null
  const sales = data?.sales.data ?? null
  const previousSales = data?.previousSales.data ?? null
  const orderSummary = data?.orderSummary.data ?? null
  const recentOrders = data?.recentOrders.data ?? null
  const profitability = data?.profitability.data ?? null
  const waste = data?.waste.data ?? null
  const ingredients = data?.ingredients.data ?? null
  const plan = data?.plan.data ?? null
  const branchInventory = data?.branchInventory ?? null
  const expenseSummary = data?.expenseSummary ?? null
  const forecastNeeds = plan?.items.filter((item) => Number(item.suggested_purchase_quantity) > 0) ?? []
  const revenueDetail = revenueComparison(data?.sales, data?.previousSales, loading)
  const currentRevenue = sales ? formatCurrency(sales.currency, sales.revenue) : loading ? 'Loading...' : '—'
  const noSalesRecorded = sales?.sales_line_count === 0
  const refresh = () => setRefreshVersion((version) => version + 1)
  const scopeLabel = selectedBranch ? `${restaurant.name} · ${selectedBranch.name}` : restaurant.name

  return (
    <div className="space-y-8">
      <PageHeader
        actions={
          <SecondaryButton
            aria-label="Refresh dashboard"
            className="min-h-10"
            disabled={loading}
            onClick={refresh}
          >
            <RefreshCw aria-hidden="true" className={loading ? 'animate-spin' : ''} size={16} />
            Refresh
          </SecondaryButton>
        }
        description={`${ROLE_META[restaurant.role].dashboardSubtitle} (${scopeLabel} · ${current.startDate} through ${current.endDate})`}
        eyebrow={`${ROLE_META[restaurant.role].label} · ${restaurant.name}`}
        title={ROLE_META[restaurant.role].dashboardTitle}
      />

      <section
        aria-label="Role workspace summary"
        className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-bm-border bg-white px-5 py-4 shadow-sm"
      >
        <div className="space-y-0.5">
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-bm-blue-700">
            Assigned Workspace · {ROLE_META[restaurant.role].label}
          </p>
          <p className="text-sm text-bm-text">
            {restaurant.name} · {scopeLabel}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {restaurant.role === 'owner' && (
            <>
              <Link className="rounded-lg border border-bm-border px-3 py-1.5 text-xs font-medium text-bm-text hover:bg-bm-canvas" to="/restaurants">
                Restaurants
              </Link>
              <Link className="rounded-lg border border-bm-border px-3 py-1.5 text-xs font-medium text-bm-text hover:bg-bm-canvas" to="/users">
                Users &amp; Roles
              </Link>
              <Link className="rounded-lg border border-bm-border px-3 py-1.5 text-xs font-medium text-bm-text hover:bg-bm-canvas" to="/settings">
                Settings
              </Link>
            </>
          )}
          {restaurant.role === 'manager' && (
            <>
              <Link className="rounded-lg border border-bm-border px-3 py-1.5 text-xs font-medium text-bm-text hover:bg-bm-canvas" to="/menu">
                Menu Management
              </Link>
              <Link className="rounded-lg border border-bm-border px-3 py-1.5 text-xs font-medium text-bm-text hover:bg-bm-canvas" to="/sales">
                Sales Management
              </Link>
              <Link className="rounded-lg border border-bm-border px-3 py-1.5 text-xs font-medium text-bm-text hover:bg-bm-canvas" to="/inventory">
                Inventory
              </Link>
            </>
          )}
          {restaurant.role === 'analyst' && (
            <>
              <Link className="rounded-lg border border-bm-border px-3 py-1.5 text-xs font-medium text-bm-text hover:bg-bm-canvas" to="/analytics">
                Analytics
              </Link>
              <Link className="rounded-lg border border-bm-border px-3 py-1.5 text-xs font-medium text-bm-text hover:bg-bm-canvas" to="/menu-profitability">
                Menu Profitability
              </Link>
              <Link className="rounded-lg border border-bm-border px-3 py-1.5 text-xs font-medium text-bm-text hover:bg-bm-canvas" to="/forecasts">
                Demand Forecasting
              </Link>
            </>
          )}
        </div>
      </section>

      <section aria-labelledby="dashboard-kpis-heading" className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h3 className="text-lg font-semibold tracking-tight text-bm-text" id="dashboard-kpis-heading">
              Key performance indicators
            </h3>
            <p className="mt-1 text-sm text-bm-muted">
              Verified measures for the selected date range. Unsupported metrics remain unavailable.
            </p>
          </div>
          {sales?.latest_business_date && (
            <p className="text-xs text-bm-muted">
              Latest recorded sales date: {sales.latest_business_date}
            </p>
          )}
        </div>
        <StaggerContainer className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <StaggerItem>
            <StatCard
              detail={sales?.sales_line_count === 0 ? 'No sales lines recorded in this period' : revenueDetail}
              icon={<DollarSign aria-hidden="true" size={18} />}
              label="Total revenue"
              value={currentRevenue}
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              detail={
                orderSummary
                  ? `${orderSummary.open_orders} open · ${orderSummary.cancelled_orders} cancelled`
                  : loading
                    ? 'Loading order counts...'
                    : 'Order metrics unavailable'
              }
              icon={<ShoppingBag aria-hidden="true" size={18} />}
              label="Total orders"
              value={
                orderSummary ? (
                  orderSummary.completed_orders.toLocaleString()
                ) : (
                  <UnavailableKpi reason="Order summary is unavailable." value="Unavailable" />
                )
              }
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              detail="Completed order revenue divided by completed order count."
              icon={<ClipboardList aria-hidden="true" size={18} />}
              label="Average order value"
              value={
                orderSummary?.average_order_value !== null &&
                  orderSummary?.average_order_value !== undefined ? (
                  formatCurrency(orderSummary.currency, orderSummary.average_order_value)
                ) : (
                  <UnavailableKpi reason="No completed orders in this period." value="Unavailable" />
                )
              }
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              detail="Historical cost-of-goods is not available from the current API."
              icon={<BarChart3 aria-hidden="true" size={18} />}
              label="Gross profit"
              value={
                <UnavailableKpi
                  reason="Complete historical cost-of-goods data is unavailable."
                  value="Unavailable"
                />
              }
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              detail="No complete historical ingredient-cost coverage metric is exposed."
              icon={<Package aria-hidden="true" size={18} />}
              label="Food cost percentage"
              value={
                <UnavailableKpi
                  reason="A verified restaurant-wide food-cost percentage is unavailable."
                  value="Unavailable"
                />
              }
            />
          </StaggerItem>
          <StaggerItem>
            <StatCard
              detail="Waste quantity has no prepared-or-sold denominator."
              icon={<Trash2 aria-hidden="true" size={18} />}
              label="Food waste percentage"
              value={
                <UnavailableKpi
                  reason="The current API does not provide a waste percentage denominator."
                  value="Unavailable"
                />
              }
            />
          </StaggerItem>
        </StaggerContainer>
        {data?.sales.error && (
          <ErrorState
            message={data.sales.error}
            onRetry={refresh}
            title="Revenue data could not be loaded"
          />
        )}
        {!loading &&
          !data?.sales.error &&
          noSalesRecorded &&
          (!recentOrders || recentOrders.length === 0) && (
            <EmptyState
              action={
                <Link
                  className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-bm-blue-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-bm-blue-800"
                  to="/data"
                >
                  Import sales data
                </Link>
              }
              description="Get started with your restaurant data by importing historical sales, creating menu items and categories, or recording live orders."
              icon={BarChart3}
              secondaryAction={
                <Link
                  className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-bm-border bg-white px-4 py-2 text-sm font-semibold text-bm-text transition hover:bg-slate-50"
                  to="/orders"
                >
                  Create order
                </Link>
              }
              title="Get started with restaurant data"
            />
          )}
      </section>

      <section aria-labelledby="dashboard-sales-heading" className="space-y-4">
        <div>
          <h3 className="text-lg font-semibold tracking-tight text-bm-text" id="dashboard-sales-heading">
            Sales analytics
          </h3>
          <p className="mt-1 text-sm text-bm-muted">
            Charts and breakdowns use recorded sales lines, completed orders, and menu records.
          </p>
        </div>
        <div className="grid gap-4 xl:grid-cols-2">
          <Panel
            description="Two real period totals from the sales summary API; not a daily time series."
            title="Revenue period comparison"
          >
            {loading ? (
              <ChartSkeleton label="Loading revenue comparisons..." />
            ) : data?.sales.error ? (
              <ErrorState message={data.sales.error} onRetry={refresh} />
            ) : data?.previousSales.error ? (
              <ErrorState
                message={data.previousSales.error}
                onRetry={refresh}
                title="Previous-period revenue could not be loaded"
              />
            ) : sales && previousSales ? (
              <Suspense fallback={<ChartSkeleton label="Preparing revenue chart..." />}>
                <RevenueComparisonChart current={sales} previous={previousSales} />
              </Suspense>
            ) : null}
          </Panel>

          <Panel
            action={
              <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/orders">
                Manage orders
              </Link>
            }
            description="Completed order counts and revenue grouped by business date."
            title="Daily orders"
          >
            {loading ? (
              <TableSkeleton columns={2} label="Loading order activity..." rows={4} />
            ) : data?.orderSummary.error ? (
              <ErrorState message={data.orderSummary.error} onRetry={refresh} />
            ) : !orderSummary || orderSummary.daily_counts.length === 0 ? (
              <EmptyState
                description="Complete orders to populate daily order counts and revenue trends."
                title="No completed orders in this period"
              />
            ) : (
              <ul className="divide-y divide-bm-border">
                {orderSummary.daily_counts.slice(-6).map((day) => (
                  <li
                    className="flex items-center justify-between gap-4 py-3 first:pt-0"
                    key={day.business_date}
                  >
                    <span className="text-sm font-medium text-bm-text">{day.business_date}</span>
                    <span className="text-sm text-bm-muted">
                      {day.order_count.toLocaleString()}{' '}
                      {day.order_count === 1 ? 'order' : 'orders'} ·{' '}
                      <span className="font-semibold text-bm-text">
                        {formatCurrency(orderSummary.currency, day.revenue)}
                      </span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          {expenseSummary && (
            <Panel
              action={
                <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/expenses">
                  Manage expenses
                </Link>
              }
              description="Operational expenses, ingredient waste cost, and net operating result."
              title="Expenses & waste cost"
            >
              <dl className="grid grid-cols-3 gap-3 text-sm">
                <div>
                  <dt className="text-xs text-bm-muted">Expenses</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.total_expenses)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Waste cost</dt>
                  <dd className="mt-1 font-semibold text-bm-warning">
                    {formatCurrency(expenseSummary.currency, expenseSummary.waste_cost)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Net operating</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.net_operating_result)}
                  </dd>
                </div>
              </dl>
            </Panel>
          )}

          <Panel
            description="Completed order item sales grouped by assigned menu category."
            title="Sales category distribution"
          >
            {loading ? (
              <TableSkeleton columns={3} label="Loading category sales..." rows={4} />
            ) : data?.orderSummary.error ? (
              <ErrorState message={data.orderSummary.error} onRetry={refresh} />
            ) : !orderSummary || orderSummary.category_sales.length === 0 ? (
              <EmptyState
                description="Category distribution populates as completed orders record categorized menu items."
                title="No categorized order sales yet"
              />
            ) : (
              <ul className="divide-y divide-bm-border">
                {orderSummary.category_sales.slice(0, 6).map((entry) => (
                  <li
                    className="flex items-center justify-between gap-4 py-3 first:pt-0"
                    key={entry.category_id ?? entry.category_name}
                  >
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium text-bm-text">
                        {entry.category_name}
                      </span>
                      <span className="text-xs text-bm-muted">
                        {formatQuantity(entry.units_sold)} units sold
                      </span>
                    </span>
                    <span className="shrink-0 text-sm font-semibold text-bm-text">
                      {formatCurrency(orderSummary.currency, entry.revenue)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          {expenseSummary && (
            <Panel
              action={
                <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/expenses">
                  Manage expenses
                </Link>
              }
              description="Operational expenses, ingredient waste cost, and net operating result."
              title="Expenses & waste cost"
            >
              <dl className="grid grid-cols-3 gap-3 text-sm">
                <div>
                  <dt className="text-xs text-bm-muted">Expenses</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.total_expenses)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Waste cost</dt>
                  <dd className="mt-1 font-semibold text-bm-warning">
                    {formatCurrency(expenseSummary.currency, expenseSummary.waste_cost)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Net operating</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.net_operating_result)}
                  </dd>
                </div>
              </dl>
            </Panel>
          )}

          <Panel
            description="Ranked by recorded units sold for menu items matched by name."
            title="Top-selling menu items"
          >
            {loading ? (
              <ChartSkeleton label="Loading menu performance..." />
            ) : data?.profitability.error ? (
              <ErrorState message={data.profitability.error} onRetry={refresh} />
            ) : profitability ? (
              <Suspense fallback={<ChartSkeleton label="Preparing menu chart..." />}>
                <TopSellingItemsChart profitability={profitability} />
              </Suspense>
            ) : null}
          </Panel>
        </div>
      </section>

      <section aria-labelledby="dashboard-operations-heading" className="space-y-4">
        <div>
          <h3 className="text-lg font-semibold tracking-tight text-bm-text" id="dashboard-operations-heading">
            Restaurant operations
          </h3>
          <p className="mt-1 text-sm text-bm-muted">
            Inventory and waste information shown here is sourced from the selected restaurant's records.
          </p>
        </div>
        <div className="grid gap-4 xl:grid-cols-2">
          <Panel
            action={
              <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/ingredients">
                Manage ingredients
              </Link>
            }
            description="Current balances as returned by the ingredients API; units are not combined."
            title="Inventory status"
          >
            {loading ? (
              <TableSkeleton columns={3} label="Loading ingredient stock..." rows={4} />
            ) : data?.ingredients.error ? (
              <ErrorState message={data.ingredients.error} onRetry={refresh} />
            ) : !ingredients || ingredients.length === 0 ? (
              <EmptyState
                description="Add ingredient records to review current stock balances."
                title="No ingredient inventory recorded"
              />
            ) : (
              <>
                <ul className="divide-y divide-bm-border">
                  {ingredients.slice(0, 6).map((ingredient) => (
                    <li className="flex items-center justify-between gap-4 py-3 first:pt-0" key={ingredient.id}>
                      <span className="min-w-0 truncate text-sm font-medium text-bm-text">
                        {ingredient.name}
                      </span>
                      <span className="shrink-0 text-sm text-bm-muted">
                        {formatQuantity(ingredient.current_stock)} {ingredient.unit}
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="mt-3 text-xs leading-5 text-bm-muted">
                  {branchInventory ? (
                    branchInventory.low_stock_count > 0 ? (
                      <Link className="font-semibold text-bm-warning hover:underline" to="/inventory">
                        {branchInventory.low_stock_count} low-stock branch alert
                        {branchInventory.low_stock_count === 1 ? '' : 's'} active
                      </Link>
                    ) : (
                      <Link className="font-semibold text-bm-blue-700 hover:underline" to="/inventory">
                        All branch stock thresholds healthy
                      </Link>
                    )
                  ) : (
                    'No minimum-stock thresholds are exposed by the current API; low-stock alerts cannot be calculated.'
                  )}
                </p>
              </>
            )}
          </Panel>

          {expenseSummary && (
            <Panel
              action={
                <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/expenses">
                  Manage expenses
                </Link>
              }
              description="Operational expenses, ingredient waste cost, and net operating result."
              title="Expenses & waste cost"
            >
              <dl className="grid grid-cols-3 gap-3 text-sm">
                <div>
                  <dt className="text-xs text-bm-muted">Expenses</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.total_expenses)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Waste cost</dt>
                  <dd className="mt-1 font-semibold text-bm-warning">
                    {formatCurrency(expenseSummary.currency, expenseSummary.waste_cost)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Net operating</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.net_operating_result)}
                  </dd>
                </div>
              </dl>
            </Panel>
          )}

          <Panel
            action={
              <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/ingredient-planner">
                Ingredient planner
              </Link>
            }
            description="Based on the latest saved data-sufficient demand forecast."
            title="Forecasted ingredient needs"
          >
            {loading ? (
              <TableSkeleton columns={3} label="Checking saved forecast..." rows={4} />
            ) : data?.plan.error ? (
              <ErrorState message={data.plan.error} onRetry={refresh} />
            ) : data?.plan.unavailable ? (
              <EmptyState
                description="Create a data-sufficient demand forecast before reviewing forecast-based purchase needs."
                title="No saved demand forecast"
              />
            ) : forecastNeeds.length === 0 ? (
              <EmptyState
                description="The saved forecast does not currently indicate a purchase quantity for configured ingredients."
                title="No forecasted purchase needs"
              />
            ) : (
              <ul className="divide-y divide-bm-border">
                {forecastNeeds.slice(0, 6).map((item) => (
                  <li className="flex items-center justify-between gap-4 py-3 first:pt-0" key={item.ingredient_id}>
                    <span className="min-w-0 truncate text-sm font-medium text-bm-text">{item.name}</span>
                    <span className="shrink-0 text-sm font-semibold text-bm-warning">
                      {formatQuantity(item.suggested_purchase_quantity)} {item.unit}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          {expenseSummary && (
            <Panel
              action={
                <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/expenses">
                  Manage expenses
                </Link>
              }
              description="Operational expenses, ingredient waste cost, and net operating result."
              title="Expenses & waste cost"
            >
              <dl className="grid grid-cols-3 gap-3 text-sm">
                <div>
                  <dt className="text-xs text-bm-muted">Expenses</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.total_expenses)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Waste cost</dt>
                  <dd className="mt-1 font-semibold text-bm-warning">
                    {formatCurrency(expenseSummary.currency, expenseSummary.waste_cost)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Net operating</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.net_operating_result)}
                  </dd>
                </div>
              </dl>
            </Panel>
          )}

          <Panel
            action={
              <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/orders">
                Open orders
              </Link>
            }
            description="Latest recorded restaurant and branch orders."
            title="Recent orders"
          >
            {loading ? (
              <TableSkeleton columns={3} label="Loading recent orders..." rows={4} />
            ) : data?.recentOrders.error ? (
              <ErrorState message={data.recentOrders.error} onRetry={refresh} />
            ) : !recentOrders || recentOrders.length === 0 ? (
              <EmptyState
                description="Create an order to start tracking open, completed, and cancelled orders."
                title="No orders recorded yet"
              />
            ) : (
              <ul className="divide-y divide-bm-border">
                {recentOrders.map((order) => (
                  <li
                    className="flex items-center justify-between gap-4 py-3 first:pt-0"
                    key={order.id}
                  >
                    <div className="min-w-0">
                      <Link
                        className="block truncate text-sm font-medium text-bm-text hover:text-bm-blue-700"
                        to={`/orders/${order.id}`}
                      >
                        {order.order_number ?? `Order #${order.id.slice(0, 8)}`}
                      </Link>
                      <span className="text-xs text-bm-muted">
                        {order.branch_name ?? 'Branch'} · {order.business_date}
                      </span>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <StatusBadge
                        tone={
                          order.status === 'completed'
                            ? 'success'
                            : order.status === 'cancelled'
                              ? 'critical'
                              : 'info'
                        }
                      >
                        {order.status}
                      </StatusBadge>
                      <span className="text-sm font-semibold text-bm-text">
                        {formatCurrency(order.currency, order.total_amount)}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          {expenseSummary && (
            <Panel
              action={
                <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/expenses">
                  Manage expenses
                </Link>
              }
              description="Operational expenses, ingredient waste cost, and net operating result."
              title="Expenses & waste cost"
            >
              <dl className="grid grid-cols-3 gap-3 text-sm">
                <div>
                  <dt className="text-xs text-bm-muted">Expenses</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.total_expenses)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Waste cost</dt>
                  <dd className="mt-1 font-semibold text-bm-warning">
                    {formatCurrency(expenseSummary.currency, expenseSummary.waste_cost)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Net operating</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.net_operating_result)}
                  </dd>
                </div>
              </dl>
            </Panel>
          )}

          <Panel
            action={
              <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/purchases">
                Open purchases
              </Link>
            }
            description="No purchase-order or receiving activity endpoint is currently registered."
            title="Recent purchase activity"
          >
            <EmptyState
              description="Purchase activity cannot be displayed until purchase and receiving APIs are available."
              title="Purchases are not connected"
            />
          </Panel>

          <Panel
            action={
              <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/waste">
                View food waste
              </Link>
            }
            description="Aggregated by item and unit for the selected date range."
            title="Waste recorded"
          >
            {loading ? (
              <TableSkeleton columns={3} label="Loading waste summary..." rows={4} />
            ) : data?.waste.error ? (
              <ErrorState message={data.waste.error} onRetry={refresh} />
            ) : !waste || waste.items.length === 0 ? (
              <EmptyState
                description="Record food waste to make waste observations available."
                title="No waste recorded in this period"
              />
            ) : (
              <ul className="divide-y divide-bm-border">
                {waste.items.slice(0, 6).map((item) => (
                  <li
                    className="flex items-center justify-between gap-4 py-3 first:pt-0"
                    key={`${item.item_name}:${item.unit}`}
                  >
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium text-bm-text">{item.item_name}</span>
                      <span className="text-xs text-bm-muted">
                        {item.record_count.toLocaleString()} {item.record_count === 1 ? 'record' : 'records'}
                      </span>
                    </span>
                    <span className="shrink-0 text-sm text-bm-muted">
                      {formatQuantity(item.wasted_quantity)} {item.unit}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          {expenseSummary && (
            <Panel
              action={
                <Link className="text-xs font-semibold text-bm-blue-700 hover:underline" to="/expenses">
                  Manage expenses
                </Link>
              }
              description="Operational expenses, ingredient waste cost, and net operating result."
              title="Expenses & waste cost"
            >
              <dl className="grid grid-cols-3 gap-3 text-sm">
                <div>
                  <dt className="text-xs text-bm-muted">Expenses</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.total_expenses)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Waste cost</dt>
                  <dd className="mt-1 font-semibold text-bm-warning">
                    {formatCurrency(expenseSummary.currency, expenseSummary.waste_cost)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-bm-muted">Net operating</dt>
                  <dd className="mt-1 font-semibold text-bm-text">
                    {formatCurrency(expenseSummary.currency, expenseSummary.net_operating_result)}
                  </dd>
                </div>
              </dl>
            </Panel>
          )}
        </div>
      </section>

      <DashboardInsights
        dateRange={current}
        key={`${restaurant.id}:${current.startDate}:${current.endDate}:${refreshVersion}`}
        plan={plan}
        planError={data?.plan.error ?? null}
        planUnavailable={data?.plan.unavailable ?? false}
        profitability={profitability}
        loading={loading}
        sales={sales}
        salesError={data?.sales.error ?? null}
        waste={waste}
        wasteError={data?.waste.error ?? null}
      />

      {noSalesRecorded && (
        <EmptyState
          action={
            <Link
              className="inline-flex items-center gap-2 rounded-lg bg-bm-blue-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-bm-navy-900"
              to="/data"
            >
              <Plus aria-hidden="true" size={16} />
              Add or import sales
            </Link>
          }
          description="BizMind only reports metrics calculated from saved business records. Add sales data to populate revenue and menu performance."
          icon={Utensils}
          title="Start with recorded business data"
        />
      )}

      <section aria-labelledby="dashboard-actions-heading">
        <div className="mb-4">
          <h3 className="text-lg font-semibold tracking-tight text-bm-text" id="dashboard-actions-heading">
            Quick actions
          </h3>
          <p className="mt-1 text-sm text-bm-muted">Go directly to common restaurant workflows.</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <QuickAction icon={Plus} label="Add sales" to="/sales" />
          <QuickAction icon={ShoppingBag} label="Create order" to="/orders" />
          <QuickAction icon={CookingPot} label="Add menu item" to="/menu" />
          <QuickAction icon={Trash2} label="Record waste" to="/waste" />
          <QuickAction icon={Package} label="Update inventory" to="/ingredients" />
          <QuickAction icon={FileText} label="View reports" to="/reports" />
        </div>
      </section>

      <Suspense fallback={<ChartSkeleton />}>
        <BiDashboardSection initialBranchId={selectedBranch?.id} restaurantId={restaurant.id} />
      </Suspense>
    </div>
  )
}

function QuickAction({
  icon: Icon,
  label,
  to,
}: {
  icon: LucideIcon
  label: string
  to: string
}) {
  return (
    <Link
      className="group flex min-h-14 items-center justify-between gap-3 rounded-xl border border-bm-border bg-white px-4 py-3 text-sm font-semibold text-bm-text shadow-bm-card transition hover:-translate-y-0.5 hover:border-bm-blue-200 hover:text-bm-blue-700"
      to={to}
    >
      <span className="flex items-center gap-3">
        <Icon aria-hidden="true" className="text-bm-blue-700" size={18} />
        {label}
      </span>
      <ArrowUpRight aria-hidden="true" className="text-slate-400 transition group-hover:text-bm-blue-700" size={16} />
    </Link>
  )
}

export default DashboardPage
