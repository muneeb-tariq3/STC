import { getErrorMessage } from '@/lib/errors'
import { iconGlyph } from '@/constants/icons'

interface GlobalErrorScreenProps {
  readonly error: unknown
  readonly onRetry?: () => void
}

export function GlobalErrorScreen({ error, onRetry }: GlobalErrorScreenProps) {
  const message = getErrorMessage(error)

  return (
    <div
      role="alert"
      className="flex h-screen w-full flex-col items-center justify-center gap-md bg-background p-lg text-on-surface"
    >
      <span className="material-symbols-outlined text-5xl text-error" aria-hidden="true">
        {iconGlyph('error')}
      </span>
      <h1 className="text-heading">Something went wrong</h1>
      <p className="text-caption max-w-md text-center text-on-surface-variant">{message}</p>
      {onRetry !== undefined && (
        <button
          type="button"
          onClick={onRetry}
          className="text-button mt-md rounded-lg bg-primary px-xl py-sm text-on-primary transition-colors duration-150 hover:bg-primary-container"
        >
          Try again
        </button>
      )}
    </div>
  )
}
