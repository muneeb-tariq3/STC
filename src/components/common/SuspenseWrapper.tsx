import { Suspense } from 'react'
import type { ReactNode } from 'react'

import { LoadingScreen } from '@/components/common/LoadingScreen'

interface SuspenseWrapperProps {
  readonly children: ReactNode
  readonly fallback?: ReactNode
}

export function SuspenseWrapper({ children, fallback }: SuspenseWrapperProps) {
  return <Suspense fallback={fallback ?? <LoadingScreen />}>{children}</Suspense>
}
