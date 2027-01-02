// The browser must work formulas out exactly as the server does. Run with: npm test
import { build } from 'esbuild'
import { readFileSync } from 'node:fs'

const made = await build({ entryPoints: ['src/components/figure/formula.ts'], bundle: true, format: 'esm', write: false })
const { formula } = await import(`data:text/javascript;base64,${Buffer.from(made.outputFiles[0].text).toString('base64')}`)
let bad = 0
for (const [text, values, want] of JSON.parse(readFileSync('src/components/figure/formula.cases.json', 'utf8'))) {
  const got = formula(text)(values)
  if (want === null ? !Number.isNaN(got) : Math.abs(got - want) > 1e-9) { bad++; console.error(`${text} with ${JSON.stringify(values)} gave ${got}, not ${want}`) }
}
for (const text of ['2x', 'x+', '(x', 'x)', 'alert(1)', 'x;y', '']) {
  try { if (!Number.isNaN(formula(text)({ x: 1 }))) { bad++; console.error(`${text} should not be read`) } } catch { /* refused, as it should be */ }
}
console.log(bad ? `${bad} wrong` : 'formulas ok')
process.exit(bad ? 1 : 0)
