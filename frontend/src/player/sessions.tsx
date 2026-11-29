import { useEffect, useRef, useState } from 'react'
import { History, Monitor, SkipBack, SkipForward, Smartphone } from 'lucide-react'
import { api, useData } from '../api'
import { Cover } from '../ui'
import { locale, t } from '../i18n'
import { clock, hoursLeft, Sheet } from './ui'
import { chapterIndex, getState, seek, usePlayer, type Chapter } from './store'

/** Eine Hörsitzung aus Audiobookshelf: Position (s) am Anfang und am Ende, Zeiten in ms. */
export interface PlayedSession {
  id: string; start: number; end: number; listened: number; started_at: number; updated_at: number; client: string; app: boolean
}

const H = 3_600_000
const ASKED = 'abw-slept-asked'

function day(at: number) {
  const d = new Date(at)
  const yesterday = new Date()
  yesterday.setDate(yesterday.getDate() - 1)
  if (d.toDateString() === new Date().toDateString()) return t('heute')
  if (d.toDateString() === yesterday.toDateString()) return t('gestern')
  return d.toLocaleDateString(locale(), { weekday: 'short', day: 'numeric', month: 'short' })
}
const hm = (at: number) => new Date(at).toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit' })
const heard = (s: PlayedSession) => (s.listened < 60 ? t('<1 min') : hoursLeft(s.listened * 1000))
function chapterAt(chapters: Chapter[], sec: number) {
  const i = chapterIndex(chapters, sec)
  return i >= 0 ? chapters[i].title || t('Kapitel {{n}}', { n: i + 1 }) : null
}

/** Verlauf im Player: jede Sitzung mit Sprung an ihren Anfang oder ihr Ende. */
export function SessionsSheet({ bookId, chapters, onClose }: { bookId: number; chapters: Chapter[]; onClose: () => void }) {
  const d = useData<{ sessions: PlayedSession[] }>(`/player/book/${bookId}/sessions`)
  const [open, setOpen] = useState<string | null>(null)
  const jump = (sec: number) => { seek(sec * 1000); onClose() }
  const btn = 'flex min-h-12 flex-1 items-center justify-center gap-2 rounded-xl bg-accent/15 px-3 text-sm font-semibold text-accent hover:bg-accent/25'
  return (
    <Sheet title={t('Verlauf')} onClose={onClose}>
      {d.error && <p className="text-sm text-bad">{d.error}</p>}
      {d.loading && !d.data && <p className="text-sm text-muted">{t('Lädt…')}</p>}
      {d.data && !d.data.sessions.length && <p className="text-sm text-muted">{t('Noch keine Hörsitzungen zu diesem Buch.')}</p>}
      <ul className="flex flex-col gap-2">
        {d.data?.sessions.map(s => {
          const Icon = s.app ? Smartphone : Monitor
          const ch = chapterAt(chapters, s.start)
          return (
            <li key={s.id} className="rounded-xl bg-surface-2">
              <button type="button" onClick={() => setOpen(open === s.id ? null : s.id)} aria-expanded={open === s.id}
                className="flex min-h-14 w-full items-center gap-3 px-3 py-2 text-left">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-surface text-muted"><Icon size={17} aria-hidden /></span>
                <span className="min-w-0 flex-1">
                  <span className="block text-sm">{day(s.started_at)} · {hm(s.started_at)}–{hm(s.updated_at)}</span>
                  <span className="block truncate text-xs tabular text-muted">{[ch, `${clock(s.start * 1000)} → ${clock(s.end * 1000)}`].filter(Boolean).join(' · ')}</span>
                </span>
                <span className="shrink-0 text-sm font-semibold tabular">{heard(s)}</span>
              </button>
              {open === s.id && (
                <div className="anim-rise flex gap-2 px-3 pb-3">
                  <button type="button" className={btn} onClick={() => jump(s.start)}><SkipBack size={16} aria-hidden />{t('Zum Anfang')}<span className="font-normal tabular">{clock(s.start * 1000)}</span></button>
                  <button type="button" className={btn} onClick={() => jump(s.end)}><SkipForward size={16} aria-hidden />{t('Zum Ende')}<span className="font-normal tabular">{clock(s.end * 1000)}</span></button>
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </Sheet>
  )
}

/** Die letzte längere Sitzung der Nacht (Ende zwischen 20 und 5 Uhr), wenn seither kaum gehört wurde und die
 *  Position noch dort steht. Danach erst nach einer Pause von mindestens 3 Stunden fragen, nicht mitten in der Nacht. */
export function sleptCandidate(list: PlayedSession[], positionSec: number, now = Date.now()): PlayedSession | null {
  let after = 0
  for (const s of list) {
    const h = new Date(s.updated_at).getHours()
    if ((h >= 20 || h < 5) && s.listened >= 300) {
      const gap = now - s.updated_at
      if (gap < 3 * H || gap > 16 * H || s.end - s.start < 60 || Math.abs(positionSec - s.end) > 600) return null
      return s
    }
    after += s.listened
    if (after > 180) return null
  }
  return null
}

const asked = () => { try { return localStorage.getItem(ASKED) } catch { return null } }

/** Beim ersten Öffnen am Morgen: «Eingeschlafen?» mit Sprung an den Anfang der letzten Sitzung. */
export function SleptPrompt() {
  const { state: st } = usePlayer()
  const [s, setS] = useState<PlayedSession | null>(null)
  const checked = useRef(0)
  const bookId = st.info?.book_id ?? null
  useEffect(() => {
    if (!bookId) return
    checked.current = 0
    const check = async () => {
      if (document.hidden || Date.now() - checked.current < 10 * 60_000) return
      checked.current = Date.now()
      try {
        const r = await api<{ sessions: PlayedSession[] }>(`/player/book/${bookId}/sessions`)
        const c = sleptCandidate(r.sessions, getState().positionMs / 1000)
        if (c && c.id !== asked()) setS(c)
      } catch { /* ohne Netz nicht fragen */ }
    }
    check()
    // Die App bleibt über Nacht offen: beim Zurückkehren erneut prüfen
    document.addEventListener('visibilitychange', check)
    return () => document.removeEventListener('visibilitychange', check)
  }, [bookId])
  if (!s || s.id === asked() || bookId !== st.bookId) return null
  const answer = (back: boolean) => {
    try { localStorage.setItem(ASKED, s.id) } catch { /* privat */ }
    if (back) seek(s.start * 1000)
    setS(null)
  }
  const chapters = st.info?.chapters ?? []
  const from = chapterAt(chapters, s.start), to = chapterAt(chapters, s.end)
  return (
    <div className="anim-fade fixed inset-0 z-[70] flex flex-col items-center justify-center gap-6 bg-bg/95 p-6 text-center backdrop-blur" role="dialog" aria-modal="true" aria-labelledby="slept-title">
      <Cover src={st.cover} alt={st.title} className="w-40 max-w-[50vw] rounded-2xl shadow-2xl" />
      <div className="max-w-sm">
        <p className="flex items-center justify-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-accent"><History size={14} aria-hidden />{t('Letzte Sitzung')}</p>
        <h2 id="slept-title" className="mt-1 font-[family-name:var(--font-display)] text-2xl font-bold">{t('Eingeschlafen?')}</h2>
        <p className="mt-2 text-sm text-muted">{t('{{v0}} von {{v1}} bis {{v2}}, {{v3}} gehört.', { v0: day(s.started_at), v1: hm(s.started_at), v2: hm(s.updated_at), v3: heard(s) })}</p>
        <p className="mt-1 text-sm tabular text-muted">
          {from && to && from !== to ? t('{{v0}} bis {{v1}}', { v0: from, v1: to }) : from}{from ? ' · ' : ''}{clock(s.start * 1000)} → {clock(s.end * 1000)}
        </p>
      </div>
      <div className="flex w-full max-w-sm flex-col gap-2">
        <button type="button" onClick={() => answer(true)} className="flex min-h-12 items-center justify-center gap-2 rounded-xl bg-accent px-4 font-semibold text-on-accent">
          <SkipBack size={18} aria-hidden />{t('Zurück zum Anfang der Sitzung')}<span className="font-normal tabular">{clock(s.start * 1000)}</span>
        </button>
        <button type="button" onClick={() => answer(false)} className="min-h-11 rounded-xl px-4 text-sm text-muted hover:text-text">{t('Nein, weiter bei {{v0}}', { v0: clock(st.positionMs) })}</button>
      </div>
    </div>
  )
}
