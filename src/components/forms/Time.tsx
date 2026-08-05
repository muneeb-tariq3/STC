import { forwardRef } from 'react'
import type { InputHTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'
import { inputBase, inputInvalid } from '@/components/forms/fieldStyles'

interface TimeProps extends InputHTMLAttributes<HTMLInputElement> {
  readonly invalid?: boolean
}

export const Time = forwardRef<HTMLInputElement, TimeProps>(function Time(
  { invalid = false, className, ...rest },
  ref,
) {
  return (
    <input
      ref={ref}
      type="time"
      className={cn(inputBase, invalid && inputInvalid, className)}
      {...rest}
    />
  )
})
