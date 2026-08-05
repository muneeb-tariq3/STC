import { forwardRef } from 'react'
import type { InputHTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'
import { inputBase, inputInvalid } from '@/components/forms/fieldStyles'

interface DateProps extends InputHTMLAttributes<HTMLInputElement> {
  readonly invalid?: boolean
}

export const Date = forwardRef<HTMLInputElement, DateProps>(function Date(
  { invalid = false, className, ...rest },
  ref,
) {
  return (
    <input
      ref={ref}
      type="date"
      className={cn(inputBase, invalid && inputInvalid, className)}
      {...rest}
    />
  )
})
