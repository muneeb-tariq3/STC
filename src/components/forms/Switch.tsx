import { forwardRef } from 'react'
import type { InputHTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'

interface SwitchProps extends InputHTMLAttributes<HTMLInputElement> {
  readonly label?: string
}

export const Switch = forwardRef<HTMLInputElement, SwitchProps>(function Switch(
  { label, className, id, ...rest },
  ref,
) {
  return (
    <label
      htmlFor={id}
      className={cn('inline-flex cursor-pointer items-center gap-sm select-none', className)}
    >
      <input ref={ref} id={id} type="checkbox" role="switch" className="peer sr-only" {...rest} />
      <span className="relative h-6 w-11 rounded-full bg-outline-variant transition-colors duration-150 after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:bg-white after:shadow-sm after:transition-transform after:duration-150 peer-checked:bg-primary peer-checked:after:translate-x-5 peer-focus-visible:ring-2 peer-focus-visible:ring-primary/40 peer-focus-visible:ring-offset-2 peer-focus-visible:ring-offset-background" />
      {label !== undefined && <span className="text-body-sm text-on-surface">{label}</span>}
    </label>
  )
})
