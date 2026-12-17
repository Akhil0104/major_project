import { apiClient } from './client'
import type {
  AnalyticsGranularity,
  ImportBatchRecord,
  ImportPreview,
  ImportResult,
  SaleInput,
  SaleRecord,
  SalesAnalytics,
  SalesReportType,
  SalesSummary,
} from './types'

export async function getSales(
  restaurantId: string,
  params?: {
    start_date?: string
    end_date?: string
    branch_id?: string
    search?: string
    limit?: number
  },
) {
  const response = await apiClient.get<{ items: SaleRecord[] }>(
    `/restaurants/${restaurantId}/sales`,
    { params },
  )
  return response.data.items
}

export async function getSalesSummary(
  restaurantId: string,
  startDate: string,
  endDate: string,
  branchId?: string,
) {
  const response = await apiClient.get<SalesSummary>(
    `/restaurants/${restaurantId}/sales/summary`,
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

export async function getSalesAnalytics(
  restaurantId: string,
  startDate: string,
  endDate: string,
  options?: {
    branch_id?: string
    granularity?: AnalyticsGranularity
    item_limit?: number
  },
) {
  const response = await apiClient.get<SalesAnalytics>(
    `/restaurants/${restaurantId}/sales/analytics`,
    {
      params: {
        start_date: startDate,
        end_date: endDate,
        ...(options?.branch_id ? { branch_id: options.branch_id } : {}),
        ...(options?.granularity ? { granularity: options.granularity } : {}),
        ...(options?.item_limit ? { item_limit: options.item_limit } : {}),
      },
    },
  )
  return response.data
}

export async function exportSalesReportCsv(
  restaurantId: string,
  params: {
    report_type: SalesReportType
    start_date: string
    end_date: string
    branch_id?: string
    granularity?: AnalyticsGranularity
  },
) {
  const response = await apiClient.get<Blob>(
    `/restaurants/${restaurantId}/sales/reports/export`,
    {
      params: {
        report_type: params.report_type,
        start_date: params.start_date,
        end_date: params.end_date,
        ...(params.branch_id ? { branch_id: params.branch_id } : {}),
        ...(params.granularity ? { granularity: params.granularity } : {}),
      },
      responseType: 'blob',
    },
  )
  const disposition = response.headers['content-disposition'] as string | undefined
  const match = disposition?.match(/filename="([^"]+)"/)
  const filename =
    match?.[1] ?? `bizmind-${params.report_type}-${params.start_date}-to-${params.end_date}.csv`

  const url = URL.createObjectURL(response.data)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
  return filename
}

export async function createSale(restaurantId: string, input: SaleInput) {
  const response = await apiClient.post<SaleRecord>(
    `/restaurants/${restaurantId}/sales`,
    input,
  )
  return response.data
}

export async function updateSale(
  restaurantId: string,
  saleId: string,
  input: Partial<SaleInput>,
) {
  const response = await apiClient.patch<SaleRecord>(
    `/restaurants/${restaurantId}/sales/${saleId}`,
    input,
  )
  return response.data
}

export async function voidSale(restaurantId: string, saleId: string, reason?: string) {
  const response = await apiClient.post<SaleRecord>(
    `/restaurants/${restaurantId}/sales/${saleId}/void`,
    reason ? { reason } : {},
  )
  return response.data
}

function makeUpload(file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return formData
}

export async function previewSalesImport(
  restaurantId: string,
  file: File,
  branchId?: string,
) {
  const response = await apiClient.post<ImportPreview>(
    `/restaurants/${restaurantId}/sales/imports/preview`,
    makeUpload(file),
    { params: branchId ? { branch_id: branchId } : undefined },
  )
  return response.data
}

export async function importSales(
  restaurantId: string,
  file: File,
  branchId?: string,
) {
  const response = await apiClient.post<ImportResult>(
    `/restaurants/${restaurantId}/sales/imports`,
    makeUpload(file),
    { params: branchId ? { branch_id: branchId } : undefined },
  )
  return response.data
}

export async function getSalesImports(
  restaurantId: string,
  params?: { branch_id?: string; limit?: number },
) {
  const response = await apiClient.get<{ items: ImportBatchRecord[] }>(
    `/restaurants/${restaurantId}/sales/imports`,
    { params },
  )
  return response.data.items
}
