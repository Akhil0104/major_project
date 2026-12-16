import { apiClient } from './client'
import type { ExpenseRecord, ExpenseSummary } from './types'

export async function getExpenses(
  restaurantId: string,
  params?: {
    branch_id?: string
    category?: string
    start_date?: string
    end_date?: string
    include_voided?: boolean
    limit?: number
  },
) {
  const response = await apiClient.get<{ items: ExpenseRecord[] }>(
    `/restaurants/${restaurantId}/expenses`,
    { params },
  )
  return response.data.items
}

export async function createExpense(
  restaurantId: string,
  input: {
    branch_id?: string | null
    category: string
    amount: string
    expense_date: string
    description?: string | null
    receipt_reference?: string | null
  },
) {
  const response = await apiClient.post<ExpenseRecord>(
    `/restaurants/${restaurantId}/expenses`,
    input,
  )
  return response.data
}

export async function updateExpense(
  restaurantId: string,
  expenseId: string,
  input: { description?: string | null; receipt_reference?: string | null },
) {
  const response = await apiClient.patch<ExpenseRecord>(
    `/restaurants/${restaurantId}/expenses/${expenseId}`,
    input,
  )
  return response.data
}

export async function voidExpense(restaurantId: string, expenseId: string) {
  const response = await apiClient.post<ExpenseRecord>(
    `/restaurants/${restaurantId}/expenses/${expenseId}/void`,
  )
  return response.data
}

export async function getExpenseSummary(
  restaurantId: string,
  startDate: string,
  endDate: string,
  branchId?: string,
) {
  const response = await apiClient.get<ExpenseSummary>(
    `/restaurants/${restaurantId}/expenses/summary`,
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
