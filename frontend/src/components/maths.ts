import 'katex/dist/katex.min.css'
import rehypeKatex from 'rehype-katex'
import remarkMath from 'remark-math'

export const remark = [remarkMath, { singleDollarTextMath: false }] as const
export const rehype = [rehypeKatex, { throwOnError: false, errorColor: '#8a0b1f', strict: 'ignore', trust: false }] as const
