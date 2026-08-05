import { lazy } from 'react'

import { Navigate } from 'react-router-dom'

import { AppLayout } from '@/components/layout/AppLayout'
import { ShellLayout } from '@/components/layout/ShellLayout'

const DashboardPage = lazy(() => import('@/app/pages/DashboardPage'))
const ProjectsPage = lazy(() => import('@/app/pages/ProjectsPage'))
const TasksPage = lazy(() => import('@/app/pages/TasksPage'))
const CalendarPage = lazy(() => import('@/app/pages/CalendarPage'))
const ResourcesPage = lazy(() => import('@/app/pages/ResourcesPage'))
const SearchPage = lazy(() => import('@/app/pages/SearchPage'))
const SettingsPage = lazy(() => import('@/app/pages/SettingsPage'))
const VoicePage = lazy(() => import('@/app/pages/VoicePage'))
const AiPage = lazy(() => import('@/app/pages/AiPage'))

export const routes = [
  {
    element: <AppLayout />,
    children: [
      {
        element: <ShellLayout />,
        children: [
          { index: true, element: <Navigate to="/dashboard" replace /> },
          { path: '/dashboard', element: <DashboardPage /> },
          { path: '/projects', element: <ProjectsPage /> },
          { path: '/tasks', element: <TasksPage /> },
          { path: '/calendar', element: <CalendarPage /> },
          { path: '/resources', element: <ResourcesPage /> },
          { path: '/search', element: <SearchPage /> },
          { path: '/settings', element: <SettingsPage /> },
          { path: '/voice', element: <VoicePage /> },
          { path: '/ai', element: <AiPage /> },
          { path: '*', element: <Navigate to="/dashboard" replace /> },
        ],
      },
    ],
  },
]
