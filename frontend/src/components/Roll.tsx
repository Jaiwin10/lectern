/** A number whose digits roll to their new value. Only the digits that change move. */
export function Roll({ value }: { value: number }) {
  const digits = String(Math.round(value)).split('')
  return (
    <span className="roll">
      <span className="sr">{Math.round(value)}</span>
      {digits.map((d, i) => (
        <span className="roll-d" key={digits.length - i} aria-hidden="true">
          <span style={{ transform: `translateY(${-Number(d) * 10}%)` }}>{'0123456789'.split('').map((n) => <i key={n}>{n}</i>)}</span>
        </span>
      ))}
    </span>
  )
}
