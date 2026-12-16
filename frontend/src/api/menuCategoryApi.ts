import { apiClient } from './client'
import type {
  MenuCategory,
  MenuCategoryCreateInput,
  MenuCategoryListResponse,
  MenuCategoryUpdateInput,
} from './types'

export async function getMenuCategories(
  restaurantId: string,
  params?: { is_active?: boolean; search?: string },
) {
  const response = await apiClient.get<MenuCategoryListResponse>(
    `/restaurants/${restaurantId}/menu-categories`,
    { params },
  )
  return response.data.items
}

export async function getMenuCategory(restaurantId: string, categoryId: string) {
  const response = await apiClient.get<MenuCategory>(
    `/restaurants/${restaurantId}/menu-categories/${categoryId}`,
  )
  return response.data
}

export async function createMenuCategory(
  restaurantId: string,
  input: MenuCategoryCreateInput,
) {
  const response = await apiClient.post<MenuCategory>(
    `/restaurants/${restaurantId}/menu-categories`,
    input,
  )
  return response.data
}

export async function updateMenuCategory(
  restaurantId: string,
  categoryId: string,
  input: MenuCategoryUpdateInput,
) {
  const response = await apiClient.patch<MenuCategory>(
    `/restaurants/${restaurantId}/menu-categories/${categoryId}`,
    input,
  )
  return response.data
}
