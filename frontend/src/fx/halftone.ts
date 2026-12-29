/** A word printed in halftone dots. The pointer pulls the dots together like wet
 *  ink and flips the print around it; a press sends one ripple through them.
 *  Nothing is drawn unless something changed, so an untouched page is still. */

const VERT = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}'
const FRAG = `precision highp float;
uniform vec2 res,ptr;uniform float px,pitch,mixv,hover,level,flood;uniform vec3 rip[3];uniform vec3 ink;uniform sampler2D A,B;
const mat2 R=mat2(.7071,-.7071,.7071,.7071);const mat2 Q=mat2(.7071,.7071,-.7071,.7071);
float smin(float a,float b,float k){float h=clamp(.5+.5*(b-a)/k,0.,1.);return mix(b,a,h)-k*h*(1.-h);}
void main(){
  vec2 uv=vec2(gl_FragCoord.x,res.y*px-gl_FragCoord.y)/px;
  vec2 id=floor(R*uv/pitch);float d=9.;float reach=max(130.,min(res.x*.13,210.));
  for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){
    vec2 P=Q*((id+vec2(x,y)+.5)*pitch);vec2 q=P/res;
    float t=mix(texture2D(A,q).a,texture2D(B,q).a,mixv);
    float edge=smoothstep(1.,.35,q.y);
    float field=.15*edge*(.45+.55*q.x);
    float r=mix(field,mix(.17,.475,level),t);
    float h=exp(-dot(P-ptr,P-ptr)/(reach*reach))*hover;h=smoothstep(.18,.62,h);
    r=mix(r,mix(.64,.09,t),h);
    vec2 o=vec2(0.);
    for(int i=0;i<3;i++){float a=rip[i].z;if(a>=0.){vec2 v=P-rip[i].xy;float l=length(v);float w=exp(-pow((l-a*620.)/70.,2.))*(1.-a);o+=v/max(l,1.)*w*pitch*.7;r+=w*.16;}}
    r=max(r,.76*smoothstep(0.,.35,flood*1.35-length(P-ptr)/length(res)));
    d=smin(d,length(uv-P-o)/pitch-r,.02+.12*h);
  }
  float a=1.-smoothstep(-.6,.6,d*pitch*px);gl_FragColor=vec4(ink*a,a);
}`

const FAMILY = "'Archivo Variable'"

/** Break a title into the one to three lines that let it be printed largest. */
function fit(ctx: CanvasRenderingContext2D, text: string, w: number, h: number) {
  const words = text.trim().split(/\s+/)
  ctx.font = `800 100px ${FAMILY}`
  const width = (s: string) => ctx.measureText(s).width
  let best = { size: 0, lines: [text] }
  const consider = (lines: string[]) => {
    const size = Math.min((w / Math.max(...lines.map(width))) * 100, h / (lines.length * 0.86 + 0.12))
    if (size > best.size) best = { size, lines }
  }
  const n = Math.min(words.length, 14)
  consider([words.join(' ')])
  for (let i = 1; i < n; i++) {
    consider([words.slice(0, i).join(' '), words.slice(i).join(' ')])
    for (let j = i + 1; j < n; j++) consider([words.slice(0, i).join(' '), words.slice(i, j).join(' '), words.slice(j).join(' ')])
  }
  return best
}

export class HalftonePrint {
  private gl: WebGLRenderingContext
  private u: Record<string, WebGLUniformLocation | null> = {}
  private tex: WebGLTexture[] = []
  private w = 0
  private h = 0
  private px = 1
  private text = ''
  private pitch = 9
  private mix = 1
  private level = 1
  private levelTo = 1
  private hover = 0
  private hoverTo = 0
  private flood = 0
  private flooding = false
  private p = { x: 0, y: 0, tx: 0, ty: 0 }
  private rip: { x: number; y: number; t: number }[] = []
  private raf = 0
  private last = 0

  constructor(private canvas: HTMLCanvasElement, private still: boolean, private margin = 24, ink = [0.482, 0.031, 0.09]) {
    const gl = canvas.getContext('webgl', { premultipliedAlpha: true, antialias: false, preserveDrawingBuffer: true })
    if (!gl) throw new Error('no webgl')
    this.gl = gl
    const prog = gl.createProgram()!
    for (const [type, src] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]] as const) {
      const s = gl.createShader(type)!
      gl.shaderSource(s, src)
      gl.compileShader(s)
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) ?? 'shader')
      gl.attachShader(prog, s)
    }
    gl.linkProgram(prog)
    gl.useProgram(prog)
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
    const a = gl.getAttribLocation(prog, 'a')
    gl.enableVertexAttribArray(a)
    gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0)
    for (const k of ['res', 'ptr', 'px', 'pitch', 'mixv', 'hover', 'level', 'flood', 'rip', 'ink', 'A', 'B']) this.u[k] = gl.getUniformLocation(prog, k)
    gl.uniform3f(this.u.ink, ink[0], ink[1], ink[2])
    for (let i = 0; i < 2; i++) {
      const t = gl.createTexture()!
      gl.bindTexture(gl.TEXTURE_2D, t)
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]])
        gl.texParameteri(gl.TEXTURE_2D, k, v)
      this.tex.push(t)
    }
  }

  private print(t: WebGLTexture) {
    const c = document.createElement('canvas')
    c.width = Math.max(1, Math.round(this.w))
    c.height = Math.max(1, Math.round(this.h))
    const ctx = c.getContext('2d')!
    if (this.text.trim()) {
      const m = this.margin
      const { size, lines } = fit(ctx, this.text, this.w - m * 2, this.h - 8)
      this.pitch = Math.max(this.w < 700 ? 4.2 : 5.5, Math.min(10, size / 25))
      ctx.font = `800 ${size}px ${FAMILY}`
      // Short topics are pulled tall, like wood type, so any word fills the sheet.
      const tall = Math.max(1, Math.min(2.5, (this.h - 8) / (size * (lines.length * 0.86 + 0.12))))
      ctx.scale(1, tall)
      lines.forEach((l, i) => ctx.fillText(l, m - size * 0.04, size * (0.78 + i * 0.86)))
    }
    this.gl.bindTexture(this.gl.TEXTURE_2D, t)
    this.gl.texImage2D(this.gl.TEXTURE_2D, 0, this.gl.RGBA, this.gl.RGBA, this.gl.UNSIGNED_BYTE, c)
  }

  resize() {
    const r = this.canvas.getBoundingClientRect()
    if (!r.width || !r.height || (r.width === this.w && r.height === this.h)) return
    this.w = r.width
    this.h = r.height
    this.px = Math.min(window.devicePixelRatio, 2)
    this.canvas.width = Math.round(this.w * this.px)
    this.canvas.height = Math.round(this.h * this.px)
    this.gl.viewport(0, 0, this.canvas.width, this.canvas.height)
    this.tex.forEach((t) => this.print(t))
    this.mix = 1
    this.draw()
  }

  setText(text: string) {
    if (text === this.text) return
    this.text = text
    if (!this.w) return
    this.tex.reverse() // what was showing becomes the starting point
    this.print(this.tex[1])
    this.mix = this.still ? 1 : 0
    this.wake()
  }
  setLevel(v: number) { this.levelTo = v; if (this.still) this.level = v; this.wake() }
  move(x: number, y: number) {
    if (this.hoverTo === 0 && this.hover < 0.05) Object.assign(this.p, { x, y })
    this.p.tx = x
    this.p.ty = y
    this.hoverTo = 1
    this.wake()
  }
  leave() { this.hoverTo = 0; this.wake() }
  press(x: number, y: number) {
    if (this.still) return
    this.rip = [...this.rip.slice(-2), { x, y, t: 0 }]
    this.wake()
  }
  /** Ink runs out from a point until the whole print is solid. */
  fill(x: number, y: number) {
    Object.assign(this.p, { x, y, tx: x, ty: y })
    this.flooding = true
    this.wake()
  }
  drain() { this.flooding = false; this.flood = 0; this.wake() }

  private wake() {
    if (!this.raf) { this.last = performance.now(); this.raf = requestAnimationFrame(this.frame) }
  }
  private frame = (now: number) => {
    const dt = Math.max(0, Math.min(50, now - this.last))
    this.last = now
    const k = (rate: number) => (this.still ? 1 : 1 - Math.exp(-dt / rate))
    this.mix = Math.min(1, this.mix + dt / 240)
    this.hover += (this.hoverTo - this.hover) * k(90)
    this.level += (this.levelTo - this.level) * k(220)
    this.p.x += (this.p.tx - this.p.x) * k(45)
    this.p.y += (this.p.ty - this.p.y) * k(45)
    if (this.flooding) this.flood = Math.min(1, this.flood + dt / 520)
    this.rip = this.rip.map((r) => ({ ...r, t: r.t + dt / 850 })).filter((r) => r.t < 1)
    this.draw()
    const busy =
      this.mix < 1 || this.rip.length || (this.flooding && this.flood < 1) ||
      Math.abs(this.hoverTo - this.hover) > 0.002 || Math.abs(this.levelTo - this.level) > 0.002 ||
      Math.hypot(this.p.tx - this.p.x, this.p.ty - this.p.y) > 0.3
    this.raf = busy ? requestAnimationFrame(this.frame) : 0
  }
  private draw() {
    const { gl, u } = this
    this.tex.forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t) })
    gl.uniform1i(u.A, 0)
    gl.uniform1i(u.B, 1)
    gl.uniform2f(u.res, this.w, this.h)
    gl.uniform2f(u.ptr, this.p.x, this.p.y)
    gl.uniform1f(u.px, this.px)
    gl.uniform1f(u.pitch, this.pitch)
    gl.uniform1f(u.mixv, 1 - (1 - this.mix) ** 3)
    gl.uniform1f(u.hover, this.hover)
    gl.uniform1f(u.level, this.level)
    gl.uniform1f(u.flood, this.flood)
    gl.uniform3fv(u.rip, [0, 1, 2].flatMap((i) => (this.rip[i] ? [this.rip[i].x, this.rip[i].y, this.rip[i].t] : [0, 0, -1])))
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
  stop() { cancelAnimationFrame(this.raf); this.raf = 0 }
}
