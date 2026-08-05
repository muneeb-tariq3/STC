import { RouterProvider } from 'react-router-dom'

import { ErrorBoundary } from '@/components/common/ErrorBoundary'
import { GlobalErrorScreen } from '@/components/common/GlobalErrorScreen'
import { SuspenseWrapper } from '@/components/common/SuspenseWrapper'
import { Dialog } from '@/components/dialogs/Dialog'
import { SnackbarProvider } from '@/components/feedback/Snackbar'
import { ToastProvider } from '@/components/feedback/Toast'
import { router } from '@/app/router/AppRouter'

export function App() {
  return (
    <ErrorBoundary
      fallback={<GlobalErrorScreen error="The application shell failed to initialize." />}
    >
      <SuspenseWrapper>
        <RouterProvider router={router} />
        <ToastProvider />
        <SnackbarProvider />
        <Dialog />
      </SuspenseWrapper>
    </ErrorBoundary>
  )
}
