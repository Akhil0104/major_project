import { apiClient } from './client'
import type {
  MenuItem,
  MenuItemCreateInput,
  MenuItemListResponse,
  MenuItemUpdateInput,
} from './types'

export async function getMenuItems(
  restaurantId: string,
  params?: { category_id?: string; uncategorized?: boolean; search?: string },
) {
  const response = await apiClient.get<MenuItemListResponse>(
    `/restaurants/${restaurantId}/menu-items`,
    { params },
  )
  return response.data.items
}

export async function getMenuItem(restaurantId: string, menuItemId: string) {
  const response = await apiClient.get<MenuItem>(
    `/restaurants/${restaurantId}/menu-items/${menuItemId}`,
  )
  return response.data
}

export async function createMenuItemRecord(
  restaurantId: string,
  input: MenuItemCreateInput,
) {
  const response = await apiClient.post<MenuItem>(
    `/restaurants/${restaurantId}/menu-items`,
    input,
  )
  return response.data
}

export async function updateMenuItem(
  restaurantId: string,
  menuItemId: string,
  input: MenuItemUpdateInput,
) {
  const response = await apiClient.patch<MenuItem>(
    `/restaurants/${restaurantId}/menu-items/${menuItemId}`,
    input,
  )
  return response.data
}
