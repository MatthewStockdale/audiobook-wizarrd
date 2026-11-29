import { useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ChevronLeft, Pause, Play, Quote, RotateCcw } from 'lucide-react'
import { useData } from '../api'
import { Cover, ErrorBox } from '../ui'
import { t } from '../i18n'
import { clock } from '../player/ui'
import { toggle, usePlayer } from '../player/store'

interface ShareInfo { title: string; author: string | null; series: string | null; sequence: string | null; cover: string; start: number; seconds: number; sender: string | null }

/** Geteilte Stelle als eigene Seite: grosses Cover, Absender und der Ausschnitt zum Anhören. */
export default function SharePage() {
  const { token } = useParams()
  const { state: st } = usePlayer()
  const info = useData<ShareInfo>(token ? `/player/share/${token}` : null)
  const audio = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState(false)
  const [pos, setPos] = useState(0)
  const d = info.data
  const playPause = () => {
    const a = audio.current
    if (!a) return
    if (!a.paused) { a.pause(); return }
    // Das laufende Hörbuch pausieren, sonst spielen beide gleichzeitig
    if (st.playing) toggle()
    if (a.ended) a.currentTime = 0
    a.play().catch(() => undefined)
  }
  const restart = () => { const a = audio.current; if (a) a.currentTime = 0 }
  return (
    // Feste Höhe des Inhaltsbereichs, das Cover nimmt den Rest: alles passt ohne Scrollen auf den Bildschirm
    <main className="anim-page mx-auto flex h-full w-full max-w-md flex-col overflow-hidden px-4 pb-3 pt-1 lg:h-[calc(100dvh-60px)]">
      <Link to="/hoeren" className="-ml-2 inline-flex min-h-11 items-center gap-1 self-start rounded-lg px-2 text-sm text-muted hover:text-text">
        <ChevronLeft size={18} aria-hidden />{t('Hören')}
      </Link>
      {info.error && <div className="mt-6"><ErrorBox message={info.error} /></div>}
      {info.loading && !d && (
        <div className="mt-6 flex flex-col items-center gap-4">
          <div className="aspect-square w-64 max-w-[70vw] animate-pulse rounded-2xl bg-surface-2" />
          <p className="text-sm text-muted">{t('Lädt…')}</p>
        </div>
      )}
      {d && (
        <div className="flex min-h-0 flex-1 flex-col items-center text-center">
          <p className="inline-flex items-center gap-1.5 rounded-full bg-accent/15 px-3 py-1 text-sm font-semibold text-accent">
            <Quote size={14} aria-hidden />{d.sender ? t('{{v0}} teilt eine Stelle', { v0: d.sender }) : t('Geteilte Stelle')}
          </p>
          <div className="flex min-h-0 w-full flex-1 items-center justify-center py-3">
            <Cover src={d.cover} alt={d.title} className="h-full max-h-72 max-w-full rounded-2xl shadow-2xl" />
          </div>
          <h1 className="line-clamp-2 font-[family-name:var(--font-display)] text-xl font-bold">{d.title}</h1>
          <p className="mt-0.5 max-w-full truncate text-sm text-muted">{[d.series && d.sequence ? `${d.series} ${d.sequence}` : null, d.author].filter(Boolean).join(' · ')}</p>
          <p className="tabular text-xs text-faint">{t('{{a}} ab {{b}}', { a: clock(d.seconds * 1000), b: clock(d.start * 1000) })}</p>
          <audio ref={audio} src={`/api/player/share/${token}/audio`} preload="auto" onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
            onEnded={() => setPlaying(false)} onTimeUpdate={e => setPos(e.currentTarget.currentTime)} />
          <div className="mt-3 w-full shrink-0">
            <input type="range" min={0} max={d.seconds} step={0.5} value={Math.min(pos, d.seconds)} aria-label={t('Position')}
              onChange={e => { const a = audio.current; if (a) a.currentTime = Number(e.target.value) }} className="h-7 w-full accent-[var(--accent)]" />
            <div className="tabular flex justify-between text-xs text-muted"><span>{clock(pos * 1000)}</span><span>{clock(d.seconds * 1000)}</span></div>
          </div>
          <div className="mt-1 flex shrink-0 items-center justify-center gap-6">
            <button type="button" onClick={restart} aria-label={t('Von vorne')} className="grid h-12 w-12 place-items-center rounded-full text-muted hover:bg-surface-2 hover:text-text">
              <RotateCcw size={22} aria-hidden />
            </button>
            <button type="button" onClick={playPause} aria-label={playing ? t('Pause') : t('Abspielen')} className="grid h-16 w-16 place-items-center rounded-full bg-accent text-on-accent shadow-lg">
              {playing ? <Pause size={30} fill="currentColor" aria-hidden /> : <Play size={30} fill="currentColor" aria-hidden className="translate-x-0.5" />}
            </button>
            <span className="h-12 w-12" aria-hidden />
          </div>
          <p className="mt-2 shrink-0 text-xs text-faint">{t('Zählt nicht als gehört und landet nicht in deiner Statistik.')}</p>
        </div>
      )}
    </main>
  )
}
