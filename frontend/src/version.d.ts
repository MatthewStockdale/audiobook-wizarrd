/** Versionsnummer aus package.json, beim Build eingesetzt (vite.config.ts). */
declare const __APP_VERSION__: string

interface Window {
  ABWAndroid?: { postMessage(message: string): void; onmessage?: ((event: MessageEvent<string>) => void) | null }
}
