import { motion } from 'framer-motion'
import { NavLink } from 'react-router-dom'

import { APP_DISPLAY_TITLE, APP_VERSION } from '@/constants/app'
import { ROUTE_META, ROUTE_ORDER, ROUTE_PATHS } from '@/constants/routes'
import { iconGlyph } from '@/constants/icons'
import { useNavigationStore } from '@/stores/navigationStore'
import { useUiStore } from '@/stores/uiStore'
import { cn } from '@/utils/classNames'

export function SidebarNav() {
  const sidebarCollapsed = useUiStore((state) => state.sidebarCollapsed)
  const currentRouteId = useNavigationStore((state) => state.currentRouteId)

  return (
    <div className="flex h-full flex-col border-r border-outline-variant/70 bg-surface-container-lowest">
      <div className="flex items-center gap-sm border-b border-outline-variant/70 px-md py-md">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary text-lg font-semibold text-on-primary">
          T
        </div>
        {!sidebarCollapsed && (
          <div className="min-w-0">
            <p className="text-label text-on-surface-variant">Desktop shell</p>
            <p className="truncate text-body text-on-surface">{APP_DISPLAY_TITLE}</p>
          </div>
        )}
      </div>

      <nav className="flex-1 overflow-y-auto px-sm py-md" aria-label="Primary">
        <ul className="space-y-1">
          {ROUTE_ORDER.map((routeId) => {
            const meta = ROUTE_META[routeId]
            const path = ROUTE_PATHS[routeId]
            const isActive = currentRouteId === routeId

            return (
              <li key={routeId}>
                <NavLink
                  to={path}
                  className={({ isPending }) =>
                    cn(
                      'flex items-center gap-sm rounded-xl px-sm py-sm text-left transition-colors duration-150',
                      isActive || isPending
                        ? 'bg-primary/10 text-primary'
                        : 'text-on-surface-variant hover:bg-surface-container hover:text-on-surface',
                      sidebarCollapsed ? 'justify-center' : 'justify-start',
                    )
                  }
                >
                  <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                    {iconGlyph(meta.icon)}
                  </span>
                  {!sidebarCollapsed && <span className="text-button">{meta.label}</span>}
                </NavLink>
              </li>
            )
          })}
        </ul>
      </nav>

      <motion.div
        initial={false}
        animate={{ opacity: sidebarCollapsed ? 0.7 : 1 }}
        transition={{ duration: 0.15 }}
        className="border-t border-outline-variant/70 px-md py-md"
      >
        <div className="flex items-center gap-sm rounded-xl bg-surface-container px-sm py-sm text-on-surface-variant">
          <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
            {iconGlyph('settings')}
          </span>
          {!sidebarCollapsed && (
            <div className="min-w-0">
              <p className="text-label">Workspace</p>
              <p className="truncate text-caption">v{APP_VERSION}</p>
            </div>
          )}
        </div>
      </motion.div>
    </div>
  )
}
