/// <reference types="vite/client" />

// Augment Vite env typing for our custom variables
interface ImportMetaEnv {
  readonly VITE_API_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}