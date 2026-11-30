import { api } from './api'
import { dateOrder } from './dates'
import { uiLang } from './i18n'

/** Sprache und Datumsformat der Push-Meldungen merkt sich der Server beim Anmelden. Nach einem Wechsel meldet sich ein schon
 *  eingeschaltetes Gerät einmal neu an, damit die Meldungen in der neuen Sprache und mit dem neuen Datumsformat kommen. */
export function syncPushLang(): void {
  const KEY = 'abw-push-lang'
  let seen: string | null = null
  try { seen = localStorage.getItem(KEY) } catch { return }
  const now = `${uiLang()}|${dateOrder()}`
  if (seen === now || !window.isSecureContext || !('serviceWorker' in navigator) || !('PushManager' in window)) return
  navigator.serviceWorker.ready.then(r => r.pushManager.getSubscription()).then(async sub => {
    if (sub) await api('/push/subscribe', { method: 'POST', body: JSON.stringify(sub.toJSON()) })
    try { localStorage.setItem(KEY, now) } catch { /* privat */ }
  }).catch(() => {})
}
