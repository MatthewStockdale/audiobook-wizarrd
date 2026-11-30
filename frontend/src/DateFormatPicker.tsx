import { DATE_FORMATS, TIME_FORMATS, browserDefaults, fmtTime, numDate, type DateFormat, type DateOrder, type TimeFormat } from './dates'
import { t } from './i18n'

const SAMPLE = new Date(2026, 11, 31, 14, 30)
const PATTERN: Record<DateOrder, string> = { dmy: 'DD/MM/YYYY', mdy: 'MM/DD/YYYY', ymd: 'YYYY-MM-DD' }

/** Beschriftung einer Wahl mit Beispiel: «MM/DD/YYYY · 12/31/2026», «Automatisch · 31.12.2026» */
function dateLabel(f: DateFormat): string {
  const order = f === 'auto' ? browserDefaults().order : f
  return `${f === 'auto' ? t('Automatisch') : PATTERN[f]} · ${numDate(SAMPLE, { order })}`
}
function timeLabel(f: TimeFormat): string {
  const h12 = f === 'auto' ? browserDefaults().h12 : f === '12'
  return `${f === 'auto' ? t('Automatisch') : f === '12' ? t('12 Stunden') : t('24 Stunden')} · ${fmtTime(SAMPLE, h12)}`
}

/** Auswahl für Datum und Uhrzeit. «inherit» bietet zusätzlich den Standard des Administrators an (leerer Wert). */
export function DateFormatPicker({ date, time, onChange, inherit, disabled, idPrefix }: {
  date: string; time: string; onChange: (date: string, time: string) => void
  inherit?: { date: DateFormat; time: TimeFormat }; disabled?: boolean; idPrefix: string
}) {
  const field = 'h-11 w-full rounded-lg border border-line bg-bg px-3 text-sm'
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label htmlFor={`${idPrefix}-date`} className="block text-sm">
        <span className="mb-1 block font-semibold">{t('Datum')}</span>
        <select id={`${idPrefix}-date`} className={field} value={date} disabled={disabled} onChange={e => onChange(e.target.value, time)}>
          {inherit && <option value="">{t('Standard ({{v0}})', { v0: dateLabel(inherit.date) })}</option>}
          {DATE_FORMATS.map(f => <option key={f} value={f}>{dateLabel(f)}</option>)}
        </select>
      </label>
      <label htmlFor={`${idPrefix}-time`} className="block text-sm">
        <span className="mb-1 block font-semibold">{t('Uhrzeit')}</span>
        <select id={`${idPrefix}-time`} className={field} value={time} disabled={disabled} onChange={e => onChange(date, e.target.value)}>
          {inherit && <option value="">{t('Standard ({{v0}})', { v0: timeLabel(inherit.time) })}</option>}
          {TIME_FORMATS.map(f => <option key={f} value={f}>{timeLabel(f)}</option>)}
        </select>
      </label>
    </div>
  )
}
