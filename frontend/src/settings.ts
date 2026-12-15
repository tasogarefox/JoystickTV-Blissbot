// Basic app settings
export const APP_NAME: string = import.meta.env.VITE_APP_NAME || 'Blissbot'
export const APP_SLUG: string = import.meta.env.VITE_APP_SLUG || 'blissbot'

// URL path settings
export const api_url: string | null = import.meta.env.VITE_API_URL || null
export const ws_url: string | null = import.meta.env.VITE_WS_URL || null

// Title settings
export const documentTitlePrefix: string = import.meta.env.VITE_DOCUMENT_TITLE_PREFIX || ''
export const documentTitleSuffix: string = import.meta.env.VITE_DOCUMENT_TITLE_SUFFIX || APP_NAME
export const documentTitleSeparator: string = import.meta.env.VITE_DOCUMENT_TITLE_SEPARATOR || ' - '
