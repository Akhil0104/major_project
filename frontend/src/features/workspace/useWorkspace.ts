import { useOutletContext } from 'react-router-dom'
import type { Branch, Restaurant } from '../../api/types'
import type { DateRangePreset } from '../../components/ui/filters'

export type WorkspaceContext = {
  restaurant: Restaurant
  restaurants: Restaurant[]
  selectedRestaurantId: string
  selectRestaurant: (restaurantId: string) => void
  refreshRestaurants: () => Promise<void>
  branches: Branch[]
  branchesLoading: boolean
  branchesError: string | null
  selectedBranch: Branch | null
  selectedBranchId: string
  selectBranch: (branchId: string) => void
  refreshBranches: () => Promise<void>
  dateRangePreset: DateRangePreset
  setDateRangePreset?: (preset: DateRangePreset) => void
}

export function useWorkspace() {
  return useOutletContext<WorkspaceContext>()
}
