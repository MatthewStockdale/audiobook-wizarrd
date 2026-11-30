// Markenzeichen: dieselbe Datei wie Favicon und App-Icon, damit überall dasselbe Logo steht.
export function Logo({ size }: { size: number }) {
  return <img src="/logo.svg" width={size} height={size} alt="" aria-hidden className="shrink-0 rounded-full" />
}
