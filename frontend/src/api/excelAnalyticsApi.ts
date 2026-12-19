import { apiClient } from './client'

export type DatasetType = 'sales' | 'inventory' | 'expenses' | 'purchases' | 'customers'

export type ExcelRowError = {
  row: number
  field: string | null
  message: string
}

export type ExcelPreviewResponse = {
  dataset_type: DatasetType
  filename: string
  file_type: 'xlsx' | 'csv'
  sheets: string[]
  selected_sheet: string
  columns: string[]
  inferred_types: Record<string, string>
  suggested_mapping: Record<string, string>
  required_fields: string[]
  optional_fields: string[]
  sample_rows: Array<Record<string, string>>
  total_rows: number
  valid_rows: number
  rejected_rows: number
  duplicate_rows: number
  is_duplicate_batch: boolean
  can_import: boolean
  row_errors: ExcelRowError[]
}

export type ExcelCommitResponse = {
  import_batch_id: string
  dataset_type: DatasetType
  filename: string
  selected_sheet: string
  branch_id: string | null
  imported_rows: number
  skipped_duplicates: number
  created_at: string
}

export type StructuredChart = {
  id: string
  chart_type: 'line' | 'bar' | 'donut'
  title: string
  subtitle?: string | null
  labels: string[]
  datasets: Array<{ label: string; data: number[] }>
  unit?: string | null
}

export type AnalyticsChartsResponse = {
  restaurant_id: string
  branch_id: string | null
  start_date: string
  end_date: string
  granularity: 'daily' | 'weekly' | 'monthly' | 'yearly'
  currency: string
  charts: StructuredChart[]
}

export type AiReportResponse = {
  restaurant_id: string
  branch_id: string | null
  start_date: string
  end_date: string
  currency: string
  question: string
  executive_summary: string
  key_metrics: Array<{ label: string; value: string }>
  charts: StructuredChart[]
  identified_trends: string[]
  observations: string[]
  recommended_actions: string[]
  uncertainty_notes: string[]
  llm_used: boolean
  model_name: string | null
}

export async function downloadExcelTemplate(restaurantId: string, datasetType: DatasetType) {
  const response = await apiClient.get<Blob>(
    `/restaurants/${restaurantId}/data-import/templates/${datasetType}`,
    { responseType: 'blob' },
  )
  return response.data
}

export async function previewExcelData(
  restaurantId: string,
  file: File,
  options: {
    dataset_type: DatasetType
    sheet_name?: string
    branch_id?: string
    column_mapping?: Record<string, string>
  },
) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('dataset_type', options.dataset_type)
  if (options.sheet_name) formData.append('sheet_name', options.sheet_name)
  if (options.branch_id) formData.append('branch_id', options.branch_id)
  if (options.column_mapping) {
    formData.append('column_mapping', JSON.stringify(options.column_mapping))
  }
  const response = await apiClient.post<ExcelPreviewResponse>(
    `/restaurants/${restaurantId}/data-import/preview`,
    formData,
  )
  return response.data
}

export async function commitExcelData(
  restaurantId: string,
  file: File,
  options: {
    dataset_type: DatasetType
    sheet_name?: string
    branch_id?: string
    column_mapping?: Record<string, string>
  },
) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('dataset_type', options.dataset_type)
  if (options.sheet_name) formData.append('sheet_name', options.sheet_name)
  if (options.branch_id) formData.append('branch_id', options.branch_id)
  if (options.column_mapping) {
    formData.append('column_mapping', JSON.stringify(options.column_mapping))
  }
  const response = await apiClient.post<ExcelCommitResponse>(
    `/restaurants/${restaurantId}/data-import/commit`,
    formData,
  )
  return response.data
}

export async function getAnalyticsCharts(
  restaurantId: string,
  params: {
    start_date: string
    end_date: string
    branch_id?: string
    granularity?: 'daily' | 'weekly' | 'monthly' | 'yearly'
  },
) {
  const response = await apiClient.get<AnalyticsChartsResponse>(
    `/restaurants/${restaurantId}/analytics/charts`,
    { params },
  )
  return response.data
}

export async function generateAiReport(
  restaurantId: string,
  input: {
    question: string
    start_date: string
    end_date: string
    branch_id?: string
    granularity?: 'daily' | 'weekly' | 'monthly' | 'yearly'
  },
) {
  const response = await apiClient.post<AiReportResponse>(
    `/restaurants/${restaurantId}/analytics/ai-report`,
    input,
  )
  return response.data
}

export async function exportAiReportXlsx(
  restaurantId: string,
  input: {
    question: string
    start_date: string
    end_date: string
    branch_id?: string
    granularity?: 'daily' | 'weekly' | 'monthly' | 'yearly'
  },
) {
  const response = await apiClient.post<Blob>(
    `/restaurants/${restaurantId}/analytics/ai-report/export`,
    input,
    { responseType: 'blob' },
  )
  return response.data
}
