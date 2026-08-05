import type { RouteMetaMap, RouteId } from '@/types/route'

export const ROUTE_PATHS: Record<RouteId, string> = {
  dashboard: '/dashboard',
  projects: '/projects',
  tasks: '/tasks',
  calendar: '/calendar',
  resources: '/resources',
  search: '/search',
  settings: '/settings',
  voice: '/voice',
  ai: '/ai',
}

export const ROUTE_META: RouteMetaMap = {
  dashboard: { label: 'Dashboard', icon: 'dashboard' },
  projects: { label: 'Projects', icon: 'folder_open' },
  tasks: { label: 'Tasks', icon: 'check_circle' },
  calendar: { label: 'Calendar', icon: 'calendar_month' },
  resources: { label: 'Resources', icon: 'inventory_2' },
  search: { label: 'Search', icon: 'search' },
  settings: { label: 'Settings', icon: 'settings' },
  voice: { label: 'Voice', icon: 'mic' },
  ai: { label: 'AI', icon: 'smart_toy' },
}

export const PRIMARY_ROUTE: RouteId = 'dashboard'

export const ROUTE_ORDER: readonly RouteId[] = [
  'dashboard',
  'projects',
  'tasks',
  'calendar',
  'resources',
  'search',
  'settings',
  'voice',
  'ai',
]
