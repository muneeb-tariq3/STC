import { forwardRef } from 'react'
import type { InputHTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'

interface CheckboxProps extends InputHTMLAttributes<HTMLInputElement> {
  readonly label?: string
}

export const Checkbox = forwardRef<HTMLInputElement, CheckboxProps>(function Checkbox(
  { label, className, id, ...rest },
  ref,
) {
  return (
    <label
      htmlFor={id}
      className={cn('inline-flex cursor-pointer items-center gap-sm select-none', className)}
    >
      <input
        ref={ref}
        id={id}
        type="checkbox"
        className="h-4 w-4 cursor-pointer rounded-sm border-outline-variant bg-surface-container-lowest accent-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 focus-visible:ring-offset-2 focus-visible:ring-offset-background"
        {...rest}
      />
      {label !== undefined && <span className="text-body-sm text-on-surface">{label}</span>}
    </label>
  )
})
