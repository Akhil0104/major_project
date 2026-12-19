import { apiClient } from './client'
import type {
  ForecastResponse,
  Ingredient,
  IngredientPlan,
  MenuProfitability,
  CopilotResponse,
  IntelligenceRadar,
  RecommendationsData,
  WasteCategory,
  WastePredictions,
  WasteRecordItem,
  WasteSummary,
} from './types'

export async function runDemandForecast(
  restaurantId: string,
  options?:
    | number
    | {
        horizon_days?: number
        branch_id?: string
        method?: 'daily_average' | 'day_of_week'
      },
) {
  const payload =
    typeof options === 'number'
      ? { horizon_days: options }
      : {
          horizon_days: options?.horizon_days ?? 7,
          ...(options?.branch_id ? { branch_id: options.branch_id } : {}),
          ...(options?.method ? { method: options.method } : {}),
        }
  const response = await apiClient.post<ForecastResponse>(
    `/restaurants/${restaurantId}/forecast/demand`,
    payload,
  )
  return response.data
}

export async function getLatestForecast(restaurantId: string, branchId?: string) {
  const response = await apiClient.get<ForecastResponse>(
    `/restaurants/${restaurantId}/forecast/latest`,
    { params: branchId ? { branch_id: branchId } : undefined },
  )
  return response.data
}

export async function createWasteRecord(
  restaurantId: string,
  input: {
    business_date: string
    item_name: string
    quantity: string
    unit: string
    reason: string
    waste_category?: WasteCategory
    branch_id?: string | null
    ingredient_id?: string | null
  },
) {
  return apiClient.post(`/restaurants/${restaurantId}/waste`, input)
}

export async function getWasteRecords(
  restaurantId: string,
  params?: {
    branch_id?: string
    start_date?: string
    end_date?: string
    reason?: string
    limit?: number
  },
) {
  const response = await apiClient.get<{ items: WasteRecordItem[] }>(
    `/restaurants/${restaurantId}/waste`,
    { params },
  )
  return response.data.items
}

export async function createWasteObservation(
  restaurantId: string,
  input: {
    business_date: string
    item_name: string
    prepared_quantity: string
    discarded_quantity: string
  },
) {
  return apiClient.post(`/restaurants/${restaurantId}/waste/observations`, input)
}

export async function getPreparationSuggestions(restaurantId: string) {
  const response = await apiClient.post<WastePredictions>(
    `/restaurants/${restaurantId}/waste/predictions`,
  )
  return response.data
}

export async function getWasteSummary(
  restaurantId: string,
  startDate: string,
  endDate: string,
  branchId?: string,
) {
  const response = await apiClient.get<WasteSummary>(
    `/restaurants/${restaurantId}/waste/summary`,
    {
      params: {
        start_date: startDate,
        end_date: endDate,
        ...(branchId ? { branch_id: branchId } : {}),
      },
    },
  )
  return response.data
}

export async function getIngredients(restaurantId: string) {
  const response = await apiClient.get<Ingredient[]>(`/restaurants/${restaurantId}/ingredients`)
  return response.data
}

export async function createIngredient(
  restaurantId: string,
  input: {
    name: string
    unit: string
    unit_cost: string
    current_stock: string
  },
) {
  return apiClient.post<Ingredient>(`/restaurants/${restaurantId}/ingredients`, input)
}

export async function createMenuItem(
  restaurantId: string,
  input: {
    name: string
    selling_price: string
    recipe: Array<{ ingredient_id: string; quantity: string }>
  },
) {
  return apiClient.post(`/restaurants/${restaurantId}/menu-items`, input)
}

export async function getMenuProfitability(
  restaurantId: string,
  startDate: string,
  endDate: string,
  options?: { branch_id?: string; category_id?: string; quadrant?: string; search?: string },
) {
  const response = await apiClient.get<MenuProfitability>(
    `/restaurants/${restaurantId}/menu/profitability`,
    { params: { start_date: startDate, end_date: endDate, ...options } },
  )
  return response.data
}

export async function getIngredientPlan(restaurantId: string, branchId?: string) {
  const response = await apiClient.get<IngredientPlan>(
    `/restaurants/${restaurantId}/ingredient-plan`,
    { params: branchId ? { branch_id: branchId } : undefined },
  )
  return response.data
}

export async function askCopilot(
  restaurantId: string,
  input: {
    question: string
    start_date: string
    end_date: string
    branch_id?: string | null
    current_page?: string | null
    history: Array<{ role: 'user' | 'assistant'; content: string }>
  },
) {
  const response = await apiClient.post<CopilotResponse>(
    `/restaurants/${restaurantId}/copilot/chat`,
    input,
  )
  return response.data
}

export type BusinessAnomalyItem = {
  id: string
  restaurant_id: string
  branch_id: string | null
  anomaly_type: 'revenue_anomaly' | 'inventory_anomaly'
  metric_name: string
  observed_value: string
  expected_value: string
  anomaly_score: string
  severity: 'low' | 'medium' | 'high' | 'critical'
  detected_at: string
  status: 'open' | 'acknowledged' | 'resolved' | 'dismissed'
  explanation: string
}

export async function getMlAnomalies(restaurantId: string): Promise<BusinessAnomalyItem[]> {
  const response = await apiClient.get<BusinessAnomalyItem[]>(
    `/restaurants/${restaurantId}/ml/anomalies`,
  )
  return response.data
}

export async function updateMlAnomalyStatus(
  restaurantId: string,
  anomalyId: string,
  status: 'open' | 'acknowledged' | 'resolved' | 'dismissed',
): Promise<BusinessAnomalyItem> {
  const response = await apiClient.patch<BusinessAnomalyItem>(
    `/restaurants/${restaurantId}/ml/anomalies/${anomalyId}`,
    { status },
  )
  return response.data
}

export async function askCopilotInsights(
  restaurantId: string,
  input: {
    question: string
    start_date: string
    end_date: string
    branch_id?: string | null
    current_page?: string | null
    history: Array<{ role: 'user' | 'assistant'; content: string }>
  },
) {
  const response = await apiClient.post<CopilotResponse>(
    `/restaurants/${restaurantId}/copilot/insights`,
    input,
  )
  return response.data
}

export async function getIntelligenceRadar(
  restaurantId: string,
  startDate: string,
  endDate: string,
  branchId?: string,
) {
  const response = await apiClient.get<IntelligenceRadar>(
    `/restaurants/${restaurantId}/intelligence/radar`,
    {
      params: {
        start_date: startDate,
        end_date: endDate,
        ...(branchId ? { branch_id: branchId } : {}),
      },
    },
  )
  return response.data
}

export type RootCauseFinding = {
  id: string
  detected_problem: string
  affected_metric: string
  supporting_data: string
  possible_root_causes: string[]
  confidence_level: 'high' | 'medium' | 'low'
  recommended_actions: string[]
}

export type RootCauseAnalysisData = {
  restaurant_id: string
  branch_id: string | null
  start_date: string
  end_date: string
  currency: string
  agents: Array<{ agent: string; summary: string }>
  findings: RootCauseFinding[]
}

export async function getRootCauseAnalysis(
  restaurantId: string,
  startDate: string,
  endDate: string,
  branchId?: string,
): Promise<RootCauseAnalysisData> {
  const response = await apiClient.get<RootCauseAnalysisData>(
    `/restaurants/${restaurantId}/intelligence/root-cause`,
    {
      params: {
        start_date: startDate,
        end_date: endDate,
        ...(branchId ? { branch_id: branchId } : {}),
      },
    },
  )
  return response.data
}

export async function getRecommendations(
  restaurantId: string,
  startDate: string,
  endDate: string,
  branchId?: string,
) {
  const response = await apiClient.get<RecommendationsData>(
    `/restaurants/${restaurantId}/intelligence/recommendations`,
    {
      params: {
        start_date: startDate,
        end_date: endDate,
        ...(branchId ? { branch_id: branchId } : {}),
      },
    },
  )
  return response.data
}
