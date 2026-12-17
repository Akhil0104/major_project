import { apiClient } from './client'
import type {
  MembershipCreateInput,
  MembershipUpdateInput,
  TeamMembership,
} from './types'

export async function getMemberships(restaurantId: string): Promise<TeamMembership[]> {
  const response = await apiClient.get<TeamMembership[]>(
    `/restaurants/${restaurantId}/memberships`,
  )
  return response.data
}

export async function assignMembership(
  restaurantId: string,
  payload: MembershipCreateInput,
): Promise<TeamMembership> {
  const response = await apiClient.post<TeamMembership>(
    `/restaurants/${restaurantId}/memberships`,
    payload,
  )
  return response.data
}

export async function updateMembership(
  restaurantId: string,
  userId: string,
  payload: MembershipUpdateInput,
): Promise<TeamMembership> {
  const response = await apiClient.patch<TeamMembership>(
    `/restaurants/${restaurantId}/memberships/${userId}`,
    payload,
  )
  return response.data
}

export async function removeMembership(restaurantId: string, userId: string): Promise<void> {
  await apiClient.delete(`/restaurants/${restaurantId}/memberships/${userId}`)
}
