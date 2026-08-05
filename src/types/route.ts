export type RouteId =
  | 'dashboard'
  | 'projects'
  | 'tasks'
  | 'calendar'
  | 'resources'
  | 'search'
  | 'settings'
  | 'voice'
  | 'ai'

export interface RouteMeta {
  readonly label: string
  readonly icon: string
}

export type RouteMetaMap = Record<RouteId, RouteMeta>
