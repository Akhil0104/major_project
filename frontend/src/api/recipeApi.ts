import { apiClient } from './client'
import type {
  Ingredient,
  IngredientUpdateInput,
  RecipeDetail,
  RecipeUpdateInput,
} from './types'

export async function getMenuItemRecipe(restaurantId: string, menuItemId: string) {
  const response = await apiClient.get<RecipeDetail>(
    `/restaurants/${restaurantId}/menu-items/${menuItemId}/recipe`,
  )
  return response.data
}

export async function updateMenuItemRecipe(
  restaurantId: string,
  menuItemId: string,
  input: RecipeUpdateInput,
) {
  const response = await apiClient.patch<RecipeDetail>(
    `/restaurants/${restaurantId}/menu-items/${menuItemId}/recipe`,
    input,
  )
  return response.data
}

export async function addRecipeIngredient(
  restaurantId: string,
  menuItemId: string,
  input: { ingredient_id: string; quantity: string },
) {
  const response = await apiClient.post<RecipeDetail>(
    `/restaurants/${restaurantId}/menu-items/${menuItemId}/recipe/ingredients`,
    input,
  )
  return response.data
}

export async function updateRecipeIngredient(
  restaurantId: string,
  menuItemId: string,
  ingredientId: string,
  input: { quantity: string },
) {
  const response = await apiClient.patch<RecipeDetail>(
    `/restaurants/${restaurantId}/menu-items/${menuItemId}/recipe/ingredients/${ingredientId}`,
    input,
  )
  return response.data
}

export async function deleteRecipeIngredient(
  restaurantId: string,
  menuItemId: string,
  ingredientId: string,
) {
  const response = await apiClient.delete<RecipeDetail>(
    `/restaurants/${restaurantId}/menu-items/${menuItemId}/recipe/ingredients/${ingredientId}`,
  )
  return response.data
}

export async function updateIngredient(
  restaurantId: string,
  ingredientId: string,
  input: IngredientUpdateInput,
) {
  const response = await apiClient.patch<Ingredient>(
    `/restaurants/${restaurantId}/ingredients/${ingredientId}`,
    input,
  )
  return response.data
}

export async function updateIngredientStock(
  restaurantId: string,
  ingredientId: string,
  currentStock: string,
) {
  const response = await apiClient.patch<Ingredient>(
    `/restaurants/${restaurantId}/ingredients/${ingredientId}/stock`,
    { current_stock: currentStock },
  )
  return response.data
}
