import { useEffect, useId, useState } from 'react'

/** A Mermaid diagram in Lectern's colours. Until it is drawn, or if it can't be, its text is shown. */
export default function Diagram({ source }: { source: string }) {
  const id = `d${useId().replace(/\W/g, '')}`
  const [svg, setSvg] = useState('')
  useEffect(() => {
    let live = true
    setSvg('')
    import('mermaid').then(async ({ default: mermaid }) => {
      mermaid.initialize({
        startOnLoad: false, securityLevel: 'strict', suppressErrorRendering: true, theme: 'base', fontFamily: 'Familjen Grotesk Variable, sans-serif',
        themeVariables: { primaryColor: '#fbe7e4', primaryTextColor: '#1b0c0f', primaryBorderColor: '#fbe7e4', lineColor: '#8a0b1f', secondaryColor: '#fdf3f1', tertiaryColor: '#fff', edgeLabelBackground: '#fff', actorBkg: '#8a0b1f', actorTextColor: '#fff', actorBorder: '#8a0b1f', signalColor: '#8a0b1f', signalTextColor: '#1b0c0f', fontSize: '17px' },
      })
      await document.fonts.ready
      const made = await mermaid.render(id, source)
      if (live) setSvg(made.svg)
    }).catch(() => document.getElementById(`d${id}`)?.remove())
    return () => { live = false }
  }, [id, source])
  // Mermaid's strict mode sanitises its own output.
  return svg ? <div className="diagram" role="img" aria-label="Diagram" dangerouslySetInnerHTML={{ __html: svg }} /> : <pre><code>{source}</code></pre>
}
