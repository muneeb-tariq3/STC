import type { HTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'

type DividerOrientation = 'horizontal' | 'vertical'

interface DividerProps extends HTMLAttributes<HTMLHRElement> {
  readonly orientation?: DividerOrientation
  readonly className?: string
}

export function Divider({ orientation = 'horizontal', className, ...rest }: DividerProps) {
  return (
    <hr
      role="separator"
      aria-orientation={orientation}
      className={cn(
        orientation === 'horizontal' ? 'my-md h-px w-full' : 'mx-md h-full w-px',
        'shrink-0 border-none bg-outline-variant/40',
        className,
      )}
      {...rest}
    />
  )
}
