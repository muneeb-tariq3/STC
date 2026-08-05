import { forwardRef } from 'react'
import type { SelectHTMLAttributes } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'
import { inputBase, inputInvalid } from '@/components/forms/fieldStyles'

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  readonly invalid?: boolean
}

export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select(
  { invalid = false, className, children, ...rest },
  ref,
) {
  return (
    <div className={cn('relative', className)}>
      <select
        ref={ref}
        className={cn(inputBase, 'appearance-none pr-xl', invalid && inputInvalid)}
        {...rest}
      >
        {children}
      </select>
      <Icon
        name="expand_more"
        size="md"
        className="pointer-events-none absolute right-md top-1/2 -translate-y-1/2 text-on-surface-variant"
        aria-hidden="true"
      />
    </div>
  )
})
