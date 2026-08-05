import { forwardRef } from 'react'
import type { InputHTMLAttributes } from 'react'

import { cn } from '@/utils/classNames'
import { inputBase, inputInvalid } from '@/components/forms/fieldStyles'

interface TextProps extends InputHTMLAttributes<HTMLInputElement> {
  readonly invalid?: boolean
}

export const Text = forwardRef<HTMLInputElement, TextProps>(function Text(
  { invalid = false, className, ...rest },
  ref,
) {
  return <input ref={ref} className={cn(inputBase, invalid && inputInvalid, className)} {...rest} />
})
