import { forwardRef } from 'react'
import type { InputHTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'
import { inputBase, inputInvalid } from '@/components/forms/fieldStyles'

interface NumberProps extends InputHTMLAttributes<HTMLInputElement> {
  readonly invalid?: boolean
}

export const Number = forwardRef<HTMLInputElement, NumberProps>(function Number(
  { invalid = false, className, ...rest },
  ref,
) {
  return (
    <input
      ref={ref}
      type="number"
      className={cn(inputBase, invalid && inputInvalid, className)}
      {...rest}
    />
  )
})
