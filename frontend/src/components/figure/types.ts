/** What backend/app/figures.py writes. */
interface Base { label: string; title: string; caption: string; try?: string }
export interface Item { name: string; detail: string; when?: string }
export interface Branch { name: string; detail: string; kids: Branch[] }
export interface PlotData extends Base {
  type: 'plot'; x: { label: string; min: number; max: number }; y: { label: string; min: number; max: number }
  curves: { name: string; f: string }[]; sliders: { name: string; label: string; min: number; max: number; value: number }[]; points: { name: string; x: string; y: string }[]
}
export interface ChartData extends Base { type: 'chart'; kind: 'bar' | 'line'; labels: string[]; series: { name: string; values: number[] }[]; unit: string }
export interface ItemsData extends Base { type: 'steps' | 'timeline' | 'layers'; loop?: boolean; items: Item[] }
export interface TreeData extends Base { type: 'tree'; root: Branch; nodes?: boolean }
export interface TraceData extends Base { type: 'trace'; frames: { cells: string[]; on: number[]; off: number[]; tags: Record<string, string>; note: string }[] }
export interface FlowData extends Base { type: 'flow'; nodes: { id: string; name: string }[]; links: { from: string; to: string; name: string }[] }
export type FigureData = PlotData | ChartData | ItemsData | TreeData | TraceData | FlowData

/** Lectern's red, then hues that stay apart for colour-blind readers. The dashes say the same without colour. */
export const INKS = ['#a3122a', '#1f77b4', '#c77f12', '#1d8a6b']
export const DASHES = [undefined, '11 5', '3 4', '12 4 3 4']
