export const env = {
  mode: import.meta.env.MODE,
  isDev: import.meta.env.DEV,
  isProd: import.meta.env.PROD,
  isServer: import.meta.env.SSR,
  appTitle: import.meta.env.VITE_APP_TITLE?.trim() || 'Titan Controls',
  appVersion: import.meta.env.VITE_APP_VERSION?.trim() || '0.1.0',
} as const
