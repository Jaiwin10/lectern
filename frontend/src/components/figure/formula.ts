/** Reads the same formulas as backend/app/figures.py, such as a*sin(b*x)^2. Both are tested on formula.cases.json. */
export type Values = Record<string, number>
type Work = (v: Values) => number

const FUNCTIONS: Record<string, (...a: number[]) => number> = {
  sin: Math.sin, cos: Math.cos, tan: Math.tan, asin: Math.asin, acos: Math.acos, atan: Math.atan, sinh: Math.sinh, cosh: Math.cosh, tanh: Math.tanh,
  exp: Math.exp, ln: Math.log, log: Math.log10, log2: Math.log2, sqrt: Math.sqrt, abs: Math.abs, min: Math.min, max: Math.max,
}
const has = (o: object, k: string) => Object.prototype.hasOwnProperty.call(o, k)
const NUMBERS: Values = { pi: Math.PI, e: Math.E }

export function formula(text: string): Work {
  const parts = text.replace(/−/g, '-').replace(/\*\*/g, '^').match(/\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|[A-Za-z_]\w*|[-+*/^(),]|\S/g) ?? []
  let at = 0
  const take = (wanted: string) => { if (parts[at] !== wanted) throw new Error(`expected ${wanted}`); at++ }

  const sum = (): Work => {
    let left = product()
    while (parts[at] === '+' || parts[at] === '-') {
      const sign = parts[at++] === '+' ? 1 : -1, a = left, b = product()
      left = (v) => a(v) + sign * b(v)
    }
    return left
  }
  const product = (): Work => {
    let left = signed()
    while (parts[at] === '*' || parts[at] === '/') {
      const times = parts[at++] === '*', a = left, b = signed()
      left = times ? (v) => a(v) * b(v) : (v) => a(v) / b(v)
    }
    return left
  }
  // -x^2 is -(x^2), and 2^-1 is allowed.
  const signed = (): Work => {
    if (parts[at] === '-') { at++; const a = signed(); return (v) => -a(v) }
    if (parts[at] === '+') { at++; return signed() }
    const base = single()
    if (parts[at] !== '^') return base
    at++
    const power = signed()
    return (v) => Math.pow(base(v), power(v))
  }
  const single = (): Work => {
    const part = parts[at++]
    if (part === undefined) throw new Error('too short')
    if (part === '(') { const inner = sum(); take(')'); return inner }
    if (/^[\d.]/.test(part)) { const n = Number(part); return () => n }
    if (!/^[A-Za-z_]/.test(part)) throw new Error(`unexpected ${part}`)
    if (parts[at] === '(' && has(FUNCTIONS, part)) {
      at++
      const args = [sum()]
      while (parts[at] === ',') { at++; args.push(sum()) }
      take(')')
      return (v) => FUNCTIONS[part](...args.map((a) => a(v)))
    }
    return (v) => (has(v, part) ? v[part] : has(NUMBERS, part) ? NUMBERS[part] : NaN)
  }
  const made = sum()
  if (at < parts.length) throw new Error(`unexpected ${parts[at]}`)
  return (v) => { const y = made(v); return Number.isFinite(y) ? y : NaN }
}

/** Round numbers that divide an axis into about this many parts. */
export function nice(low: number, high: number, about = 5): number[] {
  const raw = (high - low) / about, power = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).reduce((a, b) => (Math.abs(b - raw) < Math.abs(a - raw) ? b : a))
  const out = []
  for (let i = Math.ceil(low / step - 1e-9); i <= Math.floor(high / step + 1e-9); i++) out.push(Number((i * step).toPrecision(12)))
  return out
}

export function said(v: number): string {
  if (Math.abs(v) >= 1e7 || (v !== 0 && Math.abs(v) < 1e-3)) return v.toPrecision(2)
  return Number(v.toPrecision(Math.abs(v) < 10000 ? 4 : 12)).toLocaleString('en', { maximumFractionDigits: 6 })
}
