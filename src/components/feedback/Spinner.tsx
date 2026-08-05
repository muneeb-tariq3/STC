import { cn } from '@/utils/classNames'

export interface SpinnerProps {
  readonly size?: 'sm' | 'md' | 'lg'
  readonly inverted?: boolean
  readonly className?: string
}

const SPINNER_SIZES = {
  sm: 'h-4 w-4 border-2',
  md: 'h-6 w-6 border-2',
  lg: 'h-8 w-8 border-[3px]',
} as const

export function Spinner({ size = 'md', inverted = false, className }: SpinnerProps) {
  return (
    <span
      className={cn(
        'inline-block animate-spin rounded-full border-outline-variant',
        inverted ? 'border-t-white/70' : 'border-t-primary',
        SPINNER_SIZES[size],
        className,
      )}
      aria-hidden="true"
    />
  )
}
