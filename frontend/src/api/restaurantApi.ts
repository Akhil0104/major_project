import { apiClient } from './client'
import type {
  Restaurant,
  RestaurantCreateInput,
  RestaurantUpdateInput,
} from './types'

export async function getRestaurants() {
  const response = await apiClient.get<Restaurant[]>('/restaurants')
  return response.data
}

export async function getRestaurant(restaurantId: string) {
  const response = await apiClient.get<Restaurant>(`/restaurants/${restaurantId}`)
  return response.data
}

export async function createRestaurant(input: RestaurantCreateInput) {
  const response = await apiClient.post<Restaurant>('/restaurants', input)
  return response.data
}

export async function updateRestaurant(restaurantId: string, input: RestaurantUpdateInput) {
  const response = await apiClient.patch<Restaurant>(`/restaurants/${restaurantId}`, input)
  return response.data
}

export async function deleteRestaurant(restaurantId: string) {
  await apiClient.delete(`/restaurants/${restaurantId}`)
}