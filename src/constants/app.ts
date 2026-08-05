import type { AppMetadata } from '@/types/app'

export const APP_NAME = __APP_NAME__
export const APP_VERSION = __APP_VERSION__
export const APP_IDENTIFIER = 'com.titancontrols.desktop'
export const APP_DESCRIPTION = 'Titan Controls — Business Operating System'

export const APP_DISPLAY_TITLE = import.meta.env.VITE_APP_TITLE?.trim() || 'Titan Controls'

export const APP_METADATA: AppMetadata = {
  name: APP_NAME,
  displayTitle: APP_DISPLAY_TITLE,
  version: APP_VERSION,
  identifier: APP_IDENTIFIER,
  description: APP_DESCRIPTION,
}
