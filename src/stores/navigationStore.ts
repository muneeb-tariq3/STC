import { create } from 'zustand'

import type { RouteId } from '@/types/route'

interface NavigationState {
  readonly currentRouteId: RouteId | null
  setCurrentRoute: (routeId: RouteId | null) => void
}

export const useNavigationStore = create<NavigationState>()((set) => ({
  currentRouteId: null,
  setCurrentRoute: (routeId) => set({ currentRouteId: routeId }),
}))
