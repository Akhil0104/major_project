export type User = {
  id: string
  email: string
  full_name?: string | null
  phone?: string | null
  email_verified?: boolean
  two_factor_enabled?: boolean
  smtp_configured?: boolean
}

export type TwoFactorEnableResponse = User & {
  recovery_codes?: string[]
}

export type TokenResponse = {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: User
}

export type TwoFactorChallengeResponse = {
  requires_two_factor: true
  challenge_token: string
  expires_in: number
  delivery_channel?: 'email' | 'recovery_code_only'
  user: User
}

export type LoginResponse = TokenResponse | TwoFactorChallengeResponse

export type Restaurant = {
  id: string
  name: string
  timezone: string
  currency: string
  role: 'owner' | 'manager' | 'analyst'
  assigned_branch_id?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export type TeamMembership = {
  user_id: string
  email: string
  full_name?: string | null
  phone?: string | null
  role: 'owner' | 'manager' | 'analyst'
  branch_id?: string | null
  branch_name?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export type MembershipCreateInput = {
  email: string
  role: 'owner' | 'manager' | 'analyst'
  branch_id?: string | null
}

export type MembershipUpdateInput = {
  role?: 'owner' | 'manager' | 'analyst'
  branch_id?: string | null
}

export type RestaurantCreateInput = {
  name: string
  timezone: string
  currency: string
}

export type RestaurantUpdateInput = {
  name?: string
  timezone?: string
  currency?: string
}

export type Branch = {
  id: string
  restaurant_id: string
  name: string
  timezone: string | null
  address: string | null
  phone: string | null
  is_active: boolean
  created_at: string
  updated_at: string | null
}

export type BranchListResponse = {
  items: Branch[]
}

export type BranchCreateInput = {
  name: string
  timezone?: string | null
  address?: string | null
  phone?: string | null
}

export type BranchUpdateInput = {
  name?: string
  timezone?: string | null
  address?: string | null
  phone?: string | null
  is_active?: boolean
}

export type MenuCategory = {
  id: string
  restaurant_id: string
  name: string
  description: string | null
  display_order: number
  is_active: boolean
  created_at: string
  updated_at: string | null
}

export type MenuCategoryListResponse = {
  items: MenuCategory[]
}

export type MenuCategoryCreateInput = {
  name: string
  description?: string | null
  display_order?: number
}

export type MenuCategoryUpdateInput = {
  name?: string
  description?: string | null
  display_order?: number
  is_active?: boolean
}

export type MenuItem = {
  id: string
  restaurant_id?: string
  category_id: string | null
  category_name?: string | null
  name: string
  selling_price: string
  recipe_line_count?: number
  created_at?: string | null
  updated_at?: string | null
}

export type MenuItemListResponse = {
  items: MenuItem[]
}

export type MenuItemCreateInput = {
  name: string
  selling_price: string
  category_id?: string | null
  recipe?: Array<{ ingredient_id: string; quantity: string }>
}

export type MenuItemUpdateInput = {
  name?: string
  selling_price?: string
  category_id?: string | null
}

export type SaleInput = {
  business_date: string
  branch_id?: string | null
  item_name: string
  quantity: string
  unit_price: string
}

export type SaleSource = 'manual' | 'import' | 'order'

export type SaleRecord = {
  id: string
  business_date: string
  branch_id: string | null
  branch_name?: string | null
  item_name: string
  quantity: string
  unit_price: string
  total_amount: string
  source?: SaleSource
  order_item_id?: string | null
  import_batch_id?: string | null
  created_at?: string | null
}

export type SalesSummary = {
  restaurant_id: string
  branch_id?: string | null
  start_date: string
  end_date: string
  currency: string
  revenue: string
  units_sold: string
  sales_line_count: number
  latest_business_date: string | null
}

export type Customer = {
  id: string
  restaurant_id: string
  name: string
  email: string | null
  phone: string | null
  created_at: string
  updated_at: string
}

export type OrderStatus = 'open' | 'completed' | 'cancelled'
export type OrderSource = 'pos' | 'online' | 'manual'

export type OrderItem = {
  id: string
  restaurant_id: string
  order_id: string
  menu_item_id: string
  item_name: string
  quantity: string
  unit_price: string
  discount_amount: string
  tax_amount: string
  line_subtotal: string
  line_total: string
  created_at: string
}

export type OrderItemCreateInput = {
  menu_item_id: string
  quantity: string
  discount_amount?: string
  tax_amount?: string
}

export type OrderItemUpdateInput = {
  quantity?: string
  discount_amount?: string
  tax_amount?: string
}

export type Order = {
  id: string
  restaurant_id: string
  branch_id: string
  branch_name: string | null
  customer_id: string | null
  customer_name: string | null
  order_number: string | null
  currency: string
  status: OrderStatus
  source: OrderSource
  business_date: string
  ordered_at: string
  completed_at: string | null
  cancelled_at?: string | null
  cancellation_reason?: string | null
  created_at: string
  updated_at: string
  subtotal: string
  discount_total: string
  tax_total: string
  total_amount: string
  items: OrderItem[]
}

export type OrderCreateInput = {
  branch_id: string
  customer_id?: string | null
  order_number?: string | null
  source?: OrderSource
  business_date: string
  items: OrderItemCreateInput[]
}

export type OrderUpdateInput = {
  customer_id?: string | null
  order_number?: string | null
}

export type OrderAuditEvent = {
  id: string
  restaurant_id: string | null
  actor_id: string | null
  actor_email_snapshot: string | null
  entity_type: string
  entity_id: string
  action: string
  changes: Record<string, unknown> | null
  occurred_at: string
}

export type OrderSummary = {
  restaurant_id: string
  branch_id: string | null
  start_date: string
  end_date: string
  currency: string
  open_orders: number
  completed_orders: number
  cancelled_orders: number
  total_orders: number
  completed_revenue: string
  net_revenue?: string
  discount_total?: string
  tax_total?: string
  average_order_value: string | null
  daily_counts: Array<{
    business_date: string
    order_count: number
    revenue: string
  }>
  category_sales: Array<{
    category_id: string | null
    category_name: string
    units_sold: string
    revenue: string
    net_revenue?: string
  }>
}

export type ImportPreview = {
  valid: boolean
  row_count: number
  issues: Array<{ row: number; message: string }>
}

export type ImportResult = {
  import_id: string
  row_count: number
}

export type ImportBatchRecord = {
  id: string
  restaurant_id: string
  branch_id: string | null
  branch_name: string | null
  filename: string
  row_count: number
  file_sha256: string | null
  created_at: string
}

export type AnalyticsGranularity = 'daily' | 'weekly' | 'monthly' | 'yearly'
export type SalesReportType =
  | 'daily_summary'
  | 'branch_comparison'
  | 'item_performance'
  | 'category_performance'
  | 'sales_lines'

export type SalesTimeSeriesPoint = {
  period_start: string
  period_end: string
  label: string
  revenue: string
  units_sold: string
  sales_line_count: number
  completed_orders: number
}

export type SalesSourceMetric = {
  source: SaleSource
  revenue: string
  units_sold: string
  sales_line_count: number
  revenue_share_pct: string
}

export type BranchPerformanceMetric = {
  branch_id: string | null
  branch_name: string
  is_active: boolean | null
  revenue: string
  units_sold: string
  sales_line_count: number
  completed_orders: number
  completed_revenue: string
  net_revenue: string
  average_order_value: string | null
  revenue_share_pct: string
}

export type ItemSalesPerformanceMetric = {
  item_name: string
  menu_item_id: string | null
  category_name: string | null
  units_sold: string
  revenue: string
  sales_line_count: number
  revenue_share_pct: string
}

export type CategoryPerformanceMetric = {
  category_id: string | null
  category_name: string
  units_sold: string
  revenue: string
  sales_line_count: number
  revenue_share_pct: string
}

export type PeriodComparisonSummary = {
  previous_start_date: string
  previous_end_date: string
  previous_revenue: string
  previous_units_sold: string
  previous_sales_line_count: number
  previous_completed_orders: number
  revenue_change_pct: string | null
  units_change_pct: string | null
  orders_change_pct: string | null
}

export type SalesAnalytics = {
  restaurant_id: string
  branch_id: string | null
  start_date: string
  end_date: string
  granularity: AnalyticsGranularity
  currency: string
  total_revenue: string
  total_units_sold: string
  total_sales_line_count: number
  completed_orders: number
  completed_revenue: string
  average_order_value: string | null
  comparison: PeriodComparisonSummary
  time_series: SalesTimeSeriesPoint[]
  source_breakdown: SalesSourceMetric[]
  branch_comparison: BranchPerformanceMetric[]
  top_items: ItemSalesPerformanceMetric[]
  low_items: ItemSalesPerformanceMetric[]
  category_breakdown: CategoryPerformanceMetric[]
}

export type ForecastResponse = {
  run_id: string
  branch_id?: string | null
  status: 'ready' | 'insufficient_data'
  model_version: string
  history_start: string
  history_end: string
  coverage_days: number
  minimum_coverage_days: number
  horizon_days: number
  explanation: string
  mae?: string | null
  rmse?: string | null
  points: Array<{
    item_name: string
    forecast_date: string
    expected_quantity: string
    observed_minimum: string
    observed_maximum: string
  }>
  created_at: string
}

export type WasteCategory =
  | 'expired'
  | 'over_preparation'
  | 'spoilage'
  | 'preparation_mistakes'
  | 'damaged'
  | 'unsold'

export type WasteSummary = {
  restaurant_id: string
  branch_id?: string | null
  currency?: string | null
  start_date: string
  end_date: string
  total_waste_cost?: string
  items: Array<{
    item_name: string
    unit: string
    wasted_quantity: string
    record_count: number
  }>
  by_category?: Array<{
    waste_category: string
    wasted_quantity: string
    waste_cost: string
    record_count: number
  }>
}

export type WasteRecordItem = {
  id: string
  restaurant_id: string
  branch_id: string | null
  branch_name: string | null
  ingredient_id: string | null
  ingredient_name: string | null
  business_date: string
  item_name: string
  quantity: string
  unit: string
  reason: string
  waste_category?: WasteCategory
  estimated_cost: string | null
  created_at: string | null
}

export type Ingredient = {
  id: string
  restaurant_id?: string
  name: string
  unit: string
  unit_cost: string
  current_stock: string
  created_at?: string | null
  updated_at?: string | null
}

export type IngredientUpdateInput = {
  name?: string
  unit?: string
  unit_cost?: string
}

export type RecipeIngredientDetail = {
  restaurant_id: string
  menu_item_id: string
  ingredient_id: string
  ingredient_name: string
  unit: string
  unit_cost: string
  quantity: string
  line_cost: string
  cost_share_ratio: string | null
}

export type RecipeDetail = {
  id: string
  restaurant_id: string
  menu_item_id: string
  menu_item_name: string
  selling_price: string
  yield_quantity: string
  yield_unit: string
  instructions: string | null
  recipe_complete: boolean
  total_recipe_cost: string | null
  cost_per_serving: string | null
  contribution_per_unit: string | null
  food_cost_ratio: string | null
  food_cost_percentage: string | null
  ingredients: RecipeIngredientDetail[]
  created_at: string
  updated_at: string | null
}

export type RecipeUpdateInput = {
  yield_quantity?: string
  yield_unit?: string
  instructions?: string | null
}

export type MenuEngineeringQuadrant =
  | 'star'
  | 'plowhorse'
  | 'puzzle'
  | 'dog'
  | 'uncosted'
  | 'unclassified'

export type MenuProfitabilityItem = {
  menu_item_id: string
  name: string
  category_id?: string | null
  category_name?: string | null
  selling_price: string
  recipe_complete: boolean
  yield_quantity?: string
  yield_unit?: string
  total_recipe_cost?: string | null
  ingredient_cost_per_unit: string | null
  contribution_per_unit: string | null
  food_cost_ratio: string | null
  food_cost_percentage?: string | null
  units_sold: string
  sales_revenue: string
  estimated_ingredient_cost: string | null
  estimated_contribution: string | null
  popularity_share?: string | null
  menu_engineering_quadrant?: MenuEngineeringQuadrant | null
  profitability_rank?: number | null
}

export type MenuProfitability = {
  restaurant_id: string
  branch_id?: string | null
  start_date: string
  end_date: string
  cost_basis: string
  average_contribution_per_unit?: string | null
  popularity_threshold_units?: string | null
  total_units_sold?: string
  total_sales_revenue?: string
  quadrant_counts?: Record<string, number>
  items: MenuProfitabilityItem[]
}

export type IngredientPlan = {
  forecast_run_id: string
  horizon_days: number
  items: Array<{
    ingredient_id: string
    name: string
    unit: string
    forecast_requirement: string
    current_stock: string
    suggested_purchase_quantity: string
  }>
  menu_items_without_recipe: string[]
}

export type CopilotActionLink = {
  label: string
  path: string
  description?: string
}

export type CopilotResponse = {
  answer: string
  restaurant_id: string
  actions?: CopilotActionLink[]
  faq_sources?: string[]
  source: {
    record_type: string
    start_date: string
    end_date: string
    currency: string
    sales_line_count: number
    branch_id?: string | null
    domains?: string[]
  }
}

export type WastePredictions = {
  forecast_run_id: string
  minimum_observation_days: number
  suggestions: Array<{
    item_name: string
    forecast_date: string
    status: 'ready' | 'insufficient_data'
    expected_demand: string | null
    historical_waste_rate: string | null
    suggested_preparation_quantity: string | null
    expected_discard_quantity: string | null
    observation_days: number
    explanation: string
  }>
}

export type InventoryMovementType =
  | 'purchase_receipt'
  | 'sale_deduction'
  | 'waste'
  | 'adjustment'
  | 'transfer_in'
  | 'transfer_out'
  | 'return'

export type BranchStockItem = {
  branch_id: string
  branch_name: string
  ingredient_id: string
  ingredient_name: string
  unit: string
  unit_cost: string
  current_stock: string
  stock_value: string
  low_stock_threshold: string | null
  reorder_level: string | null
  is_low_stock: boolean
  needs_reorder: boolean
  updated_at: string | null
}

export type BranchStockSummary = {
  restaurant_id: string
  branch_id: string | null
  currency: string
  total_items: number
  low_stock_count: number
  reorder_count: number
  total_stock_value: string
  items: BranchStockItem[]
}

export type InventoryTransactionRecord = {
  id: string
  restaurant_id: string
  branch_id: string
  ingredient_id: string
  purchase_order_item_id: string | null
  order_item_id: string | null
  waste_record_id: string | null
  transfer_group_id: string | null
  movement_type: InventoryMovementType
  quantity_delta: string
  occurred_at: string
  note: string | null
  created_at: string
  branch_name: string | null
  ingredient_name: string | null
  unit: string | null
}

export type StockTransferResult = {
  transfer_group_id: string
  out_transaction: InventoryTransactionRecord
  in_transaction: InventoryTransactionRecord
}

export type SupplierRecord = {
  id: string
  restaurant_id: string
  name: string
  email: string | null
  phone: string | null
  is_active: boolean
  created_at: string
  updated_at: string
}

export type SupplierIngredientRecord = {
  id: string
  restaurant_id: string
  supplier_id: string
  ingredient_id: string
  supplier_sku: string | null
  purchase_unit: string | null
  unit_price: string
  min_order_quantity: string
  lead_time_days: number
  is_preferred: boolean
  created_at: string
  updated_at: string
  supplier_name: string | null
  ingredient_name: string | null
  ingredient_unit: string | null
}

export type PurchaseOrderStatus =
  | 'draft'
  | 'pending_approval'
  | 'approved'
  | 'rejected'
  | 'submitted'
  | 'ordered'
  | 'partially_received'
  | 'received'
  | 'cancelled'

export type PurchaseOrderPaymentStatus = 'unpaid' | 'partial' | 'paid'

export type PurchaseOrderItemRecord = {
  id: string
  restaurant_id: string
  purchase_order_id: string
  ingredient_id: string
  quantity_ordered: string
  unit_cost: string
  created_at: string
  ingredient_name: string | null
  unit: string | null
  quantity_received: string
  remaining_quantity: string
}

export type PurchaseOrderRecord = {
  id: string
  restaurant_id: string
  branch_id: string
  supplier_id: string
  status: PurchaseOrderStatus
  currency: string
  tax_amount?: string
  payment_status?: PurchaseOrderPaymentStatus
  ordered_at: string
  expected_at: string | null
  received_at: string | null
  approved_at?: string | null
  rejection_reason?: string | null
  notes: string | null
  created_at: string
  updated_at: string
  items: PurchaseOrderItemRecord[]
  branch_name: string | null
  supplier_name: string | null
  total_ordered_cost: string
  total_amount?: string
}

export type ProcurementAnalyticsResponse = {
  restaurant_id: string
  branch_id: string | null
  currency: string
  total_po_count: number
  open_po_count: number
  partially_received_count: number
  received_po_count: number
  total_ordered_spend: string
  total_received_spend: string
  by_supplier: Array<{
    supplier_id: string
    supplier_name: string
    po_count: number
    ordered_spend: string
    received_spend: string
    delivered_count: number
    on_time_count: number
  }>
  by_branch: Array<{
    branch_id: string
    branch_name: string
    po_count: number
    ordered_spend: string
  }>
  by_ingredient: Array<{
    ingredient_id: string
    ingredient_name: string
    unit: string
    quantity_ordered: string
    total_cost: string
  }>
}

export type ReorderSuggestionItem = {
  ingredient_id: string
  ingredient_name: string
  unit: string
  current_stock: string
  on_order_quantity: string
  forecast_requirement: string
  reorder_level: string | null
  suggested_quantity: string
  preferred_supplier_id: string | null
  preferred_supplier_name: string | null
  unit_price: string
  estimated_cost: string
  lead_time_days: number | null
}

export type ReorderSuggestionsResponse = {
  restaurant_id: string
  branch_id: string
  currency: string
  forecast_run_id: string | null
  horizon_days: number | null
  items: ReorderSuggestionItem[]
}

export type ExpenseRecord = {
  id: string
  restaurant_id: string
  branch_id: string | null
  branch_name: string | null
  category: string
  amount: string
  currency: string
  expense_date: string
  description: string | null
  receipt_reference: string | null
  voided_at: string | null
  created_at: string
}

export type ExpenseSummary = {
  restaurant_id: string
  branch_id: string | null
  start_date: string
  end_date: string
  currency: string
  total_expenses: string
  expense_count: number
  voided_count: number
  sales_revenue: string
  waste_cost: string
  net_operating_result: string
  by_category: Array<{
    category: string
    total_amount: string
    record_count: number
    share_pct: string
  }>
  by_branch: Array<{
    branch_id: string | null
    branch_name: string
    total_amount: string
    record_count: number
    share_pct: string
  }>
  by_month: Array<{
    month: string
    total_amount: string
    record_count: number
  }>
}

export type SignalSeverity = 'info' | 'warning' | 'critical'
export type SignalDomain =
  | 'sales'
  | 'inventory'
  | 'waste'
  | 'expenses'
  | 'menu'
  | 'forecast'
  | 'procurement'

export type IntelligenceSignal = {
  id: string
  domain: SignalDomain
  severity: SignalSeverity
  title: string
  summary: string
  metric_label: string
  metric_value: string
  action_route: string
}

export type IntelligenceRadar = {
  restaurant_id: string
  branch_id: string | null
  start_date: string
  end_date: string
  currency: string
  critical_count: number
  warning_count: number
  info_count: number
  signals: IntelligenceSignal[]
}

export type ActionRecommendation = {
  id: string
  priority: 'high' | 'medium' | 'low'
  domain: SignalDomain
  title: string
  rationale: string
  evidence: string
  target_route: string
  target_label: string
}

export type RecommendationsData = {
  restaurant_id: string
  branch_id: string | null
  start_date: string
  end_date: string
  currency: string
  recommendations: ActionRecommendation[]
}
