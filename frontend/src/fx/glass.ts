/** A grainy dark red gradient behind softly fluted glass, with real bubbles on top.
 *  Each bubble bends what is behind it. One follows the pointer; others are passed in.
 *  It draws only while something is changing. */

const VERT = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}'
const FRAG = `precision highp float;
uniform vec2 res,ptr,light;uniform float px,rib,mixv,hover,clearTo,rough,floorY,seed,dim,topY;uniform vec3 rip[3];uniform vec4 bub[13];uniform sampler2D A,B;
float h2(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
vec3 ramp(float t){
  vec3 c=mix(vec3(.075,.008,.018),vec3(.25,.016,.044),smoothstep(0.,.28,t));
  c=mix(c,vec3(.50,.030,.090),smoothstep(.22,.50,t));
  c=mix(c,vec3(.74,.075,.150),smoothstep(.46,.70,t));
  c=mix(c,vec3(.93,.36,.35),smoothstep(.68,.88,t));
  return mix(c,vec3(1.,.80,.75),smoothstep(.86,1.05,t));
}
float field(vec2 uv){
  vec2 p=uv/max(res.y,520.);vec2 l=(light/res-.5);
  p+=vec2(.30*sin(p.y*2.3+seed+l.x*1.6),.26*sin(p.x*1.7+seed*1.7-l.y*1.4));
  float a=.5+.5*sin(p.x*2.1+1.5*sin(p.y*1.5+seed)+l.x*1.3);
  float b=.5+.5*sin(p.y*2.7-p.x*1.25+seed*2.1+l.y*1.5);
  float t=a*.62+b*.50-.06;
  vec2 d=(uv-light)/max(res.y,520.);t+=.20*exp(-dot(d,d)*5.)*(.35+.65*hover);
  float y=uv.y/res.y;t*=dim*mix(.42,1.,smoothstep(0.,1.,uv.y/max(topY,1.)));return t*mix(1.,.34,smoothstep(floorY-.30,floorY+.12,y));
}
vec3 look(vec2 s,float g){
  vec3 c=ramp(field(s));vec2 q=s/res;float ink=mix(texture2D(A,q).a,texture2D(B,q).a,mixv);
  return mix(c,vec3(1.,.975,.965),ink*(.98-.06*g));
}
void main(){
  vec2 uv=vec2(gl_FragCoord.x,res.y*px-gl_FragCoord.y)/px;
  float n=fract(uv.x/rib)*2.-1.;float mid=(floor(uv.x/rib)+.5)*rib;
  float swept=1.-smoothstep(clearTo-.012,clearTo+.012,mid/res.x);
  float g=1.-swept;
  float push=0.;for(int i=0;i<3;i++){if(rip[i].z>=0.){float l=abs(mid-rip[i].x);push+=exp(-pow((l-rip[i].z*1100.)/110.,2.))*(1.-rip[i].z);}}
  float bend=n*(.62+.34*n*n)*rib*(1.+rough*3.4+push*2.2);
  float shade=0.;
  for(int i=0;i<13;i++){vec4 b=bub[i];if(b.z<1.)continue;vec2 d=uv-b.xy-vec2(0.,b.z*.16);shade=max(shade,.42*(1.-smoothstep(b.z*.72,b.z*1.34,length(d))));}
  vec3 c=look(vec2(mix(uv.x,mid+bend,g),uv.y),g);
  float edge=pow(abs(n),5.);
  c*=1.-g*edge*.34;
  c+=g*vec3(1.,.72,.70)*exp(-pow((n+.62)/.13,2.))*(.04+.13*field(uv));
  c*=1.-shade;
  for(int i=0;i<13;i++){
    vec4 b=bub[i];if(b.z<1.)continue;
    vec2 d=(uv-b.xy)/b.z;float l=length(d);if(l>1.04)continue;
    float l2=l*l;float z=sqrt(max(0.,1.-l2));
    vec2 s=b.xy+d*b.z*(.64+.52*l2*l2+.5*l2*l2*l2);
    vec3 k=look(s+vec2(0.,b.z*.10),0.)*1.06+vec3(.030,.006,.010);
    vec3 N=vec3(d,z);
    float rim=pow(1.-z,2.6);
    k+=vec3(1.,.74,.70)*rim*(.34+.38*max(0.,dot(N.xy,vec2(-.55,-.83))));
    k+=vec3(1.,.62,.58)*pow(max(0.,dot(normalize(vec3(d,z*.9)),normalize(vec3(.52,.74,.42)))),7.)*.24;
    vec2 hp=d-vec2(-.38,-.50);hp=mat2(.80,-.60,.60,.80)*hp;
    k+=vec3(1.,.95,.93)*(1.-smoothstep(.55,1.,length(hp/vec2(.25,.11))))*.72;
    k+=vec3(1.,.95,.93)*(1.-smoothstep(.4,1.,length((d-vec2(.46,.56))/.055)))*.5;
    vec3 full=mix(vec3(1.,.985,.98),vec3(.96,.80,.78),smoothstep(-.3,1.15,d.y*.8+d.x*.35+l2*.3));
    full+=vec3(1.)*(1.-smoothstep(.5,1.,length(hp/vec2(.25,.11))))*.3;
    k=mix(k,full,clamp(b.w,0.,1.));
    float a=(1.-smoothstep(1.-1.6/b.z,1.+.6/b.z,l))*clamp(b.w+1.,0.,1.);
    c=mix(c,k,a);
  }
  c+=(h2(floor(gl_FragCoord.xy))-.5)*.062;
  gl_FragColor=vec4(c,1.);
}`

const FAMILY = "'Familjen Grotesk Variable'"
const WEIGHT = 600

/** Break a title into the one to three lines that let it be set largest. */
function fit(ctx: CanvasRenderingContext2D, text: string, w: number, h: number) {
  const words = text.trim().split(/\s+/)
  ctx.font = `${WEIGHT} 100px ${FAMILY}`
  const width = (s: string) => ctx.measureText(s).width
  let best = { size: 0, lines: [text] }
  const consider = (lines: string[]) => {
    const size = Math.min((w / Math.max(...lines.map(width))) * 100, h / (lines.length * 0.92 + 0.1))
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

export interface PaneOptions { still: boolean; margin: number; top: number; seed?: number; dim?: number; span?: number }

export class GlassPane {
  private gl: WebGLRenderingContext
  private u: Record<string, WebGLUniformLocation | null> = {}
  private tex: WebGLTexture[] = []
  private w = 0
  private h = 0
  private px = 1
  private foot = 0
  private text = ''
  private mix = 1
  private rough = 0
  private hover = 0
  private hoverTo = 0
  private clear = -0.1
  private clearTo = -0.1
  private p = { x: 0, y: 0, tx: 0, ty: 0, lx: 0, ly: 0 }
  private rip: { x: number; t: number }[] = []
  private bub = new Float32Array(13 * 4)
  private raf = 0
  private last = 0

  constructor(private canvas: HTMLCanvasElement, private o: PaneOptions) {
    const gl = canvas.getContext('webgl', { alpha: false, antialias: false, preserveDrawingBuffer: true })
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
    for (const k of ['res', 'ptr', 'light', 'px', 'rib', 'mixv', 'hover', 'clearTo', 'rough', 'floorY', 'seed', 'dim', 'topY', 'rip', 'bub', 'A', 'B']) this.u[k] = gl.getUniformLocation(prog, k)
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
    const s = Math.min(window.devicePixelRatio, 2)
    c.width = Math.max(1, Math.round(this.w * s))
    c.height = Math.max(1, Math.round(this.h * s))
    const ctx = c.getContext('2d')!
    const room = this.h - this.foot - this.o.top
    if (this.text.trim() && room > 40) {
      ctx.scale(s, s)
      const { size, lines } = fit(ctx, this.text, this.w * (this.w < 900 ? 1 : this.o.span ?? 1) - this.o.margin * 2, room)
      ctx.font = `${WEIGHT} ${size}px ${FAMILY}`
      ctx.letterSpacing = `${-size * 0.03}px`
      // Sit on the sentence below, so the two read as one thing.
      const base = this.o.top + room - size * ((lines.length - 1) * 0.92 + 0.26)
      lines.forEach((l, i) => ctx.fillText(l, this.o.margin - size * 0.055, base + i * size * 0.92))
    }
    this.gl.bindTexture(this.gl.TEXTURE_2D, t)
    this.gl.texImage2D(this.gl.TEXTURE_2D, 0, this.gl.RGBA, this.gl.RGBA, this.gl.UNSIGNED_BYTE, c)
  }

  resize(foot = 0) {
    const r = this.canvas.getBoundingClientRect()
    const w = this.canvas.clientWidth || r.width
    const h = this.canvas.clientHeight || r.height
    if (!w || !h || (w === this.w && h === this.h && foot === this.foot)) return
    if (!this.w) Object.assign(this.p, { lx: w * 0.78, ly: h * 0.2, tx: w * 0.78, ty: h * 0.2 })
    this.w = w
    this.h = h
    this.foot = foot
    this.px = Math.min(window.devicePixelRatio, 1.75)
    this.canvas.width = Math.round(w * this.px)
    this.canvas.height = Math.round(h * this.px)
    this.gl.viewport(0, 0, this.canvas.width, this.canvas.height)
    this.tex.forEach((t) => this.print(t))
    this.mix = 1
    this.draw()
  }
  /** First view: the glass settles into focus once. */
  arrive() { if (!this.o.still) { this.rough = 1; this.wake() } }
  setText(text: string) {
    if (text === this.text) return
    this.text = text
    if (!this.w) return
    this.tex.reverse()
    this.print(this.tex[1])
    this.mix = this.o.still ? 1 : 0
    if (!this.o.still) this.rough = Math.max(this.rough, 0.55)
    this.wake()
  }
  /** Up to 12 bubbles as x, y, radius, fill (0 clear, 1 solid white). */
  setBubbles(b: { x: number; y: number; r: number; fill: number }[]) {
    b.slice(0, 12).forEach((v, i) => this.bub.set([v.x, v.y, v.r, v.fill], (i + 1) * 4))
    this.bub.fill(0, (Math.min(b.length, 12) + 1) * 4)
    if (!this.raf && this.w) this.draw()
  }
  /** Size of the bubble under the pointer. */
  lens = 1
  /** 0 is all glass, 1 is all clear, sweeping from the left. */
  setClear(v: number) { this.clearTo = v <= 0 ? -0.1 : v * 1.1; if (this.o.still) this.clear = this.clearTo; this.wake() }
  move(x: number, y: number) {
    if (this.hoverTo === 0 && this.hover < 0.05) Object.assign(this.p, { x, y })
    this.p.tx = x
    this.p.ty = y
    this.hoverTo = 1
    this.wake()
  }
  leave() { this.hoverTo = 0; this.wake() }
  press(x: number) {
    if (this.o.still) return
    this.rip = [...this.rip.slice(-2), { x, t: 0 }]
    this.wake()
  }
  stop() { cancelAnimationFrame(this.raf); this.raf = 0 }
  free() { this.stop(); this.gl.getExtension('WEBGL_lose_context')?.loseContext() }

  private wake() {
    if (!this.raf && this.w) { this.last = performance.now(); this.raf = requestAnimationFrame(this.frame) }
  }
  private frame = (now: number) => {
    const dt = Math.max(0, Math.min(50, now - this.last))
    this.last = now
    const { p } = this
    const k = (rate: number) => (this.o.still ? 1 : 1 - Math.exp(-dt / rate))
    this.mix = Math.min(1, this.mix + dt / 260)
    this.rough += (0 - this.rough) * k(170)
    this.hover += (this.hoverTo - this.hover) * k(110)
    this.clear += (this.clearTo - this.clear) * k(420)
    p.x += (p.tx - p.x) * k(55)
    p.y += (p.ty - p.y) * k(55)
    p.lx += (p.tx - p.lx) * k(420)
    p.ly += (p.ty - p.ly) * k(420)
    this.rip = this.rip.map((r) => ({ ...r, t: r.t + dt / 900 })).filter((r) => r.t < 1)
    this.draw()
    const busy =
      this.mix < 1 || this.rough > 0.004 || this.rip.length || Math.abs(this.hoverTo - this.hover) > 0.002 ||
      Math.abs(this.clearTo - this.clear) > 0.001 || Math.hypot(p.tx - p.x, p.ty - p.y) > 0.2 || Math.hypot(p.tx - p.lx, p.ty - p.ly) > 0.6
    this.raf = busy ? requestAnimationFrame(this.frame) : 0
  }
  private draw() {
    const { gl, u, p } = this
    this.tex.forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t) })
    gl.uniform1i(u.A, 0)
    gl.uniform1i(u.B, 1)
    gl.uniform2f(u.res, this.w, this.h)
    gl.uniform2f(u.ptr, p.x, p.y)
    gl.uniform2f(u.light, p.lx, p.ly)
    gl.uniform1f(u.px, this.px)
    gl.uniform1f(u.rib, this.w < 700 ? 13 : 26)
    gl.uniform1f(u.mixv, 1 - (1 - this.mix) ** 3)
    gl.uniform1f(u.hover, this.hover)
    gl.uniform1f(u.clearTo, this.clear)
    gl.uniform1f(u.rough, this.rough)
    gl.uniform1f(u.floorY, this.foot ? 1 - this.foot / this.h : 1.3)
    gl.uniform1f(u.seed, this.o.seed ?? 0.2)
    gl.uniform1f(u.dim, this.o.dim ?? 1)
    gl.uniform1f(u.topY, this.o.top * 2.4)
    gl.uniform3fv(u.rip, [0, 1, 2].flatMap((i) => (this.rip[i] ? [this.rip[i].x, 0, this.rip[i].t] : [0, 0, -1])))
    const reach = Math.max(58, Math.min(this.w * 0.075, 112)) * this.lens
    this.bub.set([p.x, p.y, this.hover > 0.02 ? reach * this.hover : 0, 0], 0)
    gl.uniform4fv(u.bub, this.bub)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
}

/** Two stills of the same material as CSS images: --pane through the ribs, --wash without. */
export function installPane() {
  still('--pane', 0)
  still('--wash', 1)
}
function still(name: string, clear: number) {
  const c = document.createElement('canvas')
  c.style.cssText = 'position:fixed;left:-9999px;width:1500px;height:560px'
  document.body.append(c)
  try {
    const g = new GlassPane(c, { still: true, margin: 0, top: 0, seed: 2.5, dim: 0.9 })
    g.setClear(clear)
    g.resize()
    c.toBlob((b) => {
      if (b) document.documentElement.style.setProperty(name, `url(${URL.createObjectURL(b)})`)
      g.free()
      c.remove()
    }, 'image/jpeg', 0.9)
  } catch {
    c.remove() // the CSS gradient under it stays
  }
}
