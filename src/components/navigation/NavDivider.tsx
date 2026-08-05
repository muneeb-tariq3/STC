import { cn } from '@/utils/classNames'

interface NavDividerProps {
  readonly className?: string
}

export function NavDivider({ className }: NavDividerProps) {
  return <hr className={cn('my-sm border-outline-variant/40', className)} />
}
