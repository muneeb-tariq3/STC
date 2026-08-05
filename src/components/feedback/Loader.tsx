import { Spinner } from '@/components/feedback/Spinner'
import { cn } from '@/utils/classNames'

interface LoaderProps {
  readonly label?: string
  readonly fullScreen?: boolean
  readonly className?: string
}

export function Loader({ label, fullScreen = false, className }: LoaderProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        'flex w-full flex-col items-center justify-center gap-md bg-background text-on-surface',
        fullScreen ? 'h-screen' : 'min-h-40',
        className,
      )}
    >
      <Spinner size="lg" />
      {label !== undefined && <span className="text-caption text-on-surface-variant">{label}</span>}
    </div>
  )
}
