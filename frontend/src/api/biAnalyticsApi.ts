import { apiClient } from './client'

export type BiGranularity = 'daily' | 'weekly' | 'monthly' | 'yearly'

export type BiDashboardResponse = {
  restaurant_id: string
  start_date: string
  end_date: string
  granularity: BiGranularity
  kpis: {
    currency: string
    total_revenue: string
    total_orders: number
    average_order_value: string | null
    units_sold: string
    gross_profit: string | null
    cogs?: string | null
    gross_profit_margin?: string | null
    food_cost_percentage?: string | null
    food_cost_status?: 'healthy' | 'warning' | 'high' | 'unavailable'
    inventory_value: string | null
    total_waste_cost?: string
    waste_percentage: string | null
    forecasted_revenue: string | null
    total_customers?: number
    total_products?: number
    total_expenses?: string
    net_profit?: string
    profit_margin?: string | null
    sales_growth_pct?: string | null
    customer_growth_pct?: string | null
  }
  revenue_trend: Array<{ label: string; value: string }>
  order_volume: Array<{ label: string; order_count: number }>
  sales_by_category: Array<{
    category: string
    revenue: string
    quantity: string
    cogs?: string | null
    gross_profit?: string | null
    food_cost_percentage?: string | null
  }>
  top_selling_items: Array<{ item_name: string; quantity: string; revenue: string }>
  payment_distribution: Array<{ method: string; count: number; amount: string }>
  payment_status_distribution?: Array<{ status: string; count: number; amount: string }>
  profit_and_loss?: Array<{
    label: string
    revenue: string
    expenses: string
    net_profit: string
  }>
  customer_growth?: Array<{
    label: string
    new_customers: number
    ordering_customers: number
  }>
  branch_performance: Array<{
    branch_id: string
    branch_name: string
    revenue: string
    order_count: number
  }>
  sales_forecast: Array<{
    target_date: string
    actual_revenue: string | null
    predicted_revenue: string | null
    lower_bound: string | null
    upper_bound: string | null
  }>
  inventory_status: Array<{ status: string; count: number }>
  ingredient_consumption: Array<{
    ingredient_name: string
    consumed_quantity: string
    wasted_quantity: string
    unit: string
  }>
  waste_trends: Array<{ label: string; wasted_quantity: string; waste_cost: string }>
  waste_by_category?: Array<{ category: string; wasted_quantity: string; waste_cost: string }>
  menu_engineering: Array<{
    item_name: string
    category: string | null
    popularity: string
    contribution_margin: string
    revenue: string
    quantity: string
    quadrant: 'Star' | 'Plowhorse' | 'Puzzle' | 'Dog'
  }>
  peak_hours: Array<{
    weekday: number
    weekday_label: string
    hour: number
    order_count: number
    revenue: string
  }>
  anomalies: Array<{
    id: string
    anomaly_type: string
    metric_name: string
    observed_value: string
    expected_value: string
    severity: string
    detected_at: string
    explanation: string
  }>
  expense_categories: Array<{ category: string; amount: string }>
  expense_trends: Array<{ label: string; value: string }>
  filter_options: {
    branches: Array<{ id: string; label: string }>
    categories: Array<{ id: string; label: string }>
    products: string[]
  }
}

export async function getBiDashboard(
  restaurantId: string,
  params: {
    start_date: string
    end_date: string
    branch_id?: string
    category_id?: string
    item_name?: string
    granularity?: BiGranularity
  },
): Promise<BiDashboardResponse> {
  const response = await apiClient.get<BiDashboardResponse>(
    `/restaurants/${restaurantId}/analytics/bi-dashboard`,
    { params },
  )
  return response.data
}
