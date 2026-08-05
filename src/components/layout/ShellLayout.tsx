import { motion } from 'framer-motion'
import { useEffect } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'

import { SidebarNav } from '@/components/navigation/SidebarNav'
import { ContentLayout } from '@/components/layout/ContentLayout'
import { ResponsiveLayout } from '@/components/layout/ResponsiveLayout'
import { SidebarLayout } from '@/components/layout/SidebarLayout'
import { TopNavLayout } from '@/components/layout/TopNavLayout'
import { useNavigationStore } from '@/stores/navigationStore'
import { useUiStore } from '@/stores/uiStore'
import { showSnackbar } from '@/stores/snackbarStore'
import { iconGlyph } from '@/constants/icons'
import { APP_DISPLAY_TITLE } from '@/constants/app'
import { ROUTE_META, ROUTE_PATHS } from '@/constants/routes'

export function ShellLayout() {
  const location = useLocation()
  const navigate = useNavigate()
  const setCurrentRoute = useNavigationStore((state) => state.setCurrentRoute)
  const sidebarCollapsed = useUiStore((state) => state.sidebarCollapsed)
  const toggleSidebar = useUiStore((state) => state.toggleSidebar)

  useEffect(() => {
    const matchedRoute = Object.entries(ROUTE_PATHS).find(([, path]) => path === location.pathname)
    if (matchedRoute) {
      setCurrentRoute(matchedRoute[0] as keyof typeof ROUTE_META)
    }
  }, [location.pathname, setCurrentRoute])

  const activeRoute = useNavigationStore((state) => state.currentRouteId)
  const activeMeta = activeRoute ? ROUTE_META[activeRoute] : ROUTE_META.dashboard

  return (
    <div className="flex h-screen w-full flex-col bg-background text-on-surface">
      <div className="flex h-full min-h-0 flex-1 overflow-hidden">
        <SidebarLayout
          sidebar={<SidebarNav />}
          sidebarWidth={sidebarCollapsed ? 'w-[80px]' : 'w-[280px]'}
          className="min-h-0"
        >
          <TopNavLayout
            header={
              <div className="flex h-full items-center justify-between border-b border-outline-variant/70 bg-surface-container-lowest px-lg">
                <div className="flex items-center gap-sm">
                  <button
                    type="button"
                    onClick={toggleSidebar}
                    className="flex h-10 w-10 items-center justify-center rounded-lg border border-outline-variant/70 bg-surface-container text-on-surface transition-colors duration-150 hover:bg-surface-container-high"
                    aria-label="Toggle sidebar"
                  >
                    <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                      {iconGlyph('menu')}
                    </span>
                  </button>
                  <div>
                    <p className="text-label text-on-surface-variant">{APP_DISPLAY_TITLE}</p>
                    <p className="text-body text-on-surface">{activeMeta.label}</p>
                  </div>
                </div>
                <div className="flex items-center gap-sm">
                  <button
                    type="button"
                    onClick={() => navigate(ROUTE_PATHS.search)}
                    className="flex items-center gap-2 rounded-full border border-outline-variant/70 bg-surface-container-low px-sm py-2 text-on-surface shadow-sm transition-all duration-150 hover:border-primary/40 hover:bg-surface-container-high hover:shadow-card"
                    aria-label="Search"
                  >
                    <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                      {iconGlyph('search')}
                    </span>
                    <span className="hidden text-label text-on-surface-variant sm:inline">Search</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => showSnackbar('Desktop notifications ready', undefined, 2400)}
                    className="flex h-10 w-10 items-center justify-center rounded-lg border border-outline-variant/70 bg-surface-container text-on-surface transition-colors duration-150 hover:bg-surface-container-high"
                    aria-label="Notifications"
                  >
                    <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                      {iconGlyph('notifications')}
                    </span>
                  </button>
                </div>
              </div>
            }
          >
            <ContentLayout className="bg-background">
              <ResponsiveLayout className="h-full px-lg py-lg">
                <motion.main
                  key={location.pathname}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.18, ease: 'easeOut' }}
                  className="h-full min-h-0"
                >
                  <Outlet />
                </motion.main>
              </ResponsiveLayout>
            </ContentLayout>
          </TopNavLayout>
        </SidebarLayout>
      </div>
    </div>
  )
}
