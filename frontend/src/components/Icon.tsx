const PATHS = {
  check: 'M4 10.5l4 4 8-9',
  alert: 'M10 4v7.5M10 15.2v.3',
  sides: 'M7 5L2.5 10L7 15M13 5l4.5 5L13 15',
  cross: 'M5 5l10 10M15 5L5 15',
  down: 'M5 8l5 5 5-5',
  search: 'M9 3a6 6 0 1 1 0 12A6 6 0 0 1 9 3ZM13.4 13.4L17.5 17.5',
}
export function Icon({ name, size = 16 }: { name: keyof typeof PATHS; size?: number }) {
  return (
    <svg className="icon" width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  )
}
