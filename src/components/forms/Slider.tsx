import { forwardRef, useId } from 'react'
import type { InputHTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'

interface SliderProps extends InputHTMLAttributes<HTMLInputElement> {
  readonly label?: string
}

export const Slider = forwardRef<HTMLInputElement, SliderProps>(function Slider(
  { label, className, ...rest },
  ref,
) {
  const listId = useId()

  return (
    <div className={cn('flex flex-col gap-sm', className)}>
      {label !== undefined && (
        <span className="text-body-sm font-medium text-on-surface">{label}</span>
      )}
      <input ref={ref} type="range" list={listId} className="w-full accent-primary" {...rest} />
      <datalist id={listId} />
    </div>
  )
})
