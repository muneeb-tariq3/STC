import { forwardRef } from 'react'
import type { InputHTMLAttributes } from 'react'

import { Icon } from '@/components/icons/Icon'
import { cn } from '@/utils/classNames'
import { inputBase, inputInvalid } from '@/components/forms/fieldStyles'

interface SearchProps extends InputHTMLAttributes<HTMLInputElement> {
  readonly invalid?: boolean
}

export const Search = forwardRef<HTMLInputElement, SearchProps>(function Search(
  { invalid = false, className, ...rest },
  ref,
) {
  return (
    <div className={cn('relative', className)}>
      <Icon
        name="search"
        size="md"
        className="pointer-events-none absolute left-md top-1/2 -translate-y-1/2 text-on-surface-variant"
        aria-hidden="true"
      />
      <input
        ref={ref}
        type="search"
        className={cn(inputBase, 'pl-xl', invalid && inputInvalid)}
        {...rest}
      />
    </div>
  )
})
