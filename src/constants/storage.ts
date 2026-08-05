export const STORAGE_PREFIX = 'titan.'

export const STORAGE_KEYS = {
  theme: `${STORAGE_PREFIX}theme`,
  sidebar: `${STORAGE_PREFIX}sidebar`,
  locale: `${STORAGE_PREFIX}locale`,
} as const

export type StorageKey = (typeof STORAGE_KEYS)[keyof typeof STORAGE_KEYS]
