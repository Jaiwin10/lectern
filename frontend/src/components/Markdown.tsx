import { Suspense, lazy, useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { Research } from '../types'

const Diagram = lazy(() => import('./Diagram'))
const Figure = lazy(() => import('./figure/Figure'))
type Maths = typeof import('./maths')

/** Equations are the backend's rule: $$…$$, or $…$ that isn't a price such as $5. */
const MATH = /\$\$([\s\S]+?)\$\$|(?<![\\$\w])\$(?=\S)([^$\n]+?)(?<=\S)\$(?![\w$])/g
const PICTURES = 'https://upload.wikimedia.org/'

interface SourceRef {
  title: string
  url: string
}

export function sourceIndex(research: Research | null): Record<string, SourceRef> {
  const out: Record<string, SourceRef> = {}
  if (!research) return out
  for (const s of [...research.web, ...research.books, ...research.videos]) out[s.id] = { title: s.title, url: s.url }
  return out
}

/** Header lines like "**Time:** …" directly under each other belong on separate lines. */
function separateHeaderLines(md: string): string {
  const firstH2 = md.indexOf('\n## ')
  if (firstH2 < 0) return md
  return md.slice(0, firstH2).replace(/\n(?=\*\*)/g, '\n\n') + md.slice(firstH2)
}

/** Turn [S1] into a link the renderer can recognise, but never inside code. */
function linkCitations(md: string): string {
  return separateHeaderLines(md)
    .split(/(```[\s\S]*?```|`[^`\n]*`)/g)
    .map((part, i) => (i % 2 === 1 ? part : part
      .replace(/\[([SBV]\d+)\](?!\()/g, '[$1](#cite-$1)')
      .replace(MATH, (_, block?: string, inline?: string) => (block ? ['\n\n$$', block.trim(), '$$\n\n'].join('\n') : ['$$', inline, '$$'].join('')))))
    .join('')
}

export function Markdown({ text, sources }: { text: string; sources: Record<string, SourceRef> }) {
  const [maths, setMaths] = useState<Maths | null>(null)
  const needed = text.includes('$')
  useEffect(() => { if (needed) import('./maths').then(setMaths, () => undefined) }, [needed])
  return (
    <ReactMarkdown
      remarkPlugins={maths ? [remarkGfm, [...maths.remark]] : [remarkGfm]}
      rehypePlugins={maths ? [[...maths.rehype]] : []}
      components={{
        img: ({ src, alt }) => (src?.startsWith(PICTURES) ? <img src={src} alt={alt ?? ''} loading="lazy" /> : <em>{alt}</em>),
        pre({ children }) {
          const code = (Array.isArray(children) ? children[0] : children) as React.ReactElement<{ className?: string; children?: React.ReactNode }> | undefined
          const source = String(code?.props?.children ?? '')
          if (code?.props?.className?.includes('language-figure')) return <Suspense fallback={null}><Figure source={source.trim()} /></Suspense>
          return code?.props?.className?.includes('language-mermaid')
            ? <Suspense fallback={<pre><code>{source}</code></pre>}><Diagram source={source.trim()} /></Suspense>
            : <pre>{children}</pre>
        },
        a({ href, children }) {
          if (href?.startsWith('#cite-')) {
            const id = href.slice(6)
            const src = sources[id]
            return (
              <sup className={`cite${src ? '' : ' missing'}`}>
                <a
                  href={src?.url ?? '#'}
                  target="_blank"
                  rel="noreferrer"
                  title={src ? src.title : `${id} is not one of the collected sources`}
                >
                  {id}
                </a>
              </sup>
            )
          }
          return (
            <a href={href} target="_blank" rel="noreferrer">
              {children}
            </a>
          )
        },
      }}
    >
      {linkCitations(text)}
    </ReactMarkdown>
  )
}
