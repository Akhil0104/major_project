import { apiClient } from './client'
import type {
  Branch,
  BranchCreateInput,
  BranchListResponse,
  BranchUpdateInput,
} from './types'

export async function getBranches(
  restaurantId: string,
  params?: { is_active?: boolean; search?: string },
) {
  const response = await apiClient.get<BranchListResponse>(
    `/restaurants/${restaurantId}/branches`,
    { params },
  )
  return response.data.items
}

export async function getBranch(restaurantId: string, branchId: string) {
  const response = await apiClient.get<Branch>(
    `/restaurants/${restaurantId}/branches/${branchId}`,
  )
  return response.data
}

export async function createBranch(restaurantId: string, input: BranchCreateInput) {
  const response = await apiClient.post<Branch>(
    `/restaurants/${restaurantId}/branches`,
    input,
  )
  return response.data
}

export async function updateBranch(
  restaurantId: string,
  branchId: string,
  input: BranchUpdateInput,
) {
  const response = await apiClient.patch<Branch>(
    `/restaurants/${restaurantId}/branches/${branchId}`,
    input,
  )
  return response.data
}
