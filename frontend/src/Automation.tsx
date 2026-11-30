import { t } from './i18n'

export function Switch({ on, onChange, label, hint, disabled }: { on: boolean; onChange: (v: boolean) => void; label: string; hint: string; disabled?: boolean }) {
  return (
    <label className={`flex min-h-11 cursor-pointer items-start gap-3 ${disabled ? 'opacity-50' : ''}`}>
      <button type="button" role="switch" aria-checked={on} disabled={disabled} onClick={() => onChange(!on)}
        className={`relative mt-0.5 h-6 w-11 shrink-0 rounded-full transition-colors duration-150 ${on ? 'bg-accent-strong' : 'bg-surface-2 ring-1 ring-line'}`}>
        <span className={`absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform duration-150 ${on ? 'translate-x-5' : ''}`} />
        <span className="sr-only">{label}</span>
      </button>
      <span><span className="block text-sm font-semibold">{label} <span className="font-normal text-muted">({on ? t('ein') : t('aus')})</span></span><span className="block text-sm text-muted">{hint}</span></span>
    </label>
  )
}
