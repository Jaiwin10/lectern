/** The mark: an L that is also a lectern. Slanted desk on top, post, foot. */
export function Mark({ size = 28, className = '' }: { size?: number; className?: string }) {
  return (
    <svg className={`mark ${className}`} width={size} height={size} viewBox="0 0 48 48" fill="currentColor" aria-hidden="true">
      <path className="mark-desk" d="M7 15.6 41.5 4.8l2.3 7.3L9.3 22.9z" />
      <path className="mark-post" d="M13 25.2 21.5 22.5V44H13z" />
      <path className="mark-foot" d="M21.5 36H41v8H21.5z" />
    </svg>
  )
}
