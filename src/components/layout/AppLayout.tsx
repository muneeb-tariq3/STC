import { Outlet } from 'react-router-dom'

export function AppLayout() {
  return (
    <div className="flex h-screen w-full overflow-hidden bg-background text-on-surface">
      <Outlet />
    </div>
  )
}
