/** Woven book cloth. `installCloth` makes a small tile for CSS (--cloth);
 *  `ClothCover` is the live version: light follows the pointer, text is stamped
 *  into it, and the pointer opens a liquid hole through to the page below. */

export function installCloth() {
  const n = 96
  const c = document.createElement('canvas')
  c.width = c.height = n
  const ctx = c.getContext('2d')
  if (!ctx) return
  const img = ctx.createImageData(n, n)
  const rnd = (i: number) => ((Math.sin(i * 127.1) * 43758.5453) % 1 + 1) % 1
  for (let y = 0; y < n; y++)
    for (let x = 0; x < n; x++) {
      const cx = Math.floor(x / 3)
      const cy = Math.floor(y / 3)
      const over = (cx + cy) % 2 === 0
      const f = ((over ? x : y) % 3) - 1
      const slub = over ? rnd(cx) : rnd(cy + 57)
      const v = (over ? 0.1 : -0.12) - f * 0.13 + (slub - 0.5) * 0.2 + (rnd(x * 31 + y * 17) - 0.5) * 0.08
      const o = (y * n + x) * 4
      img.data[o] = v > 0 ? 255 : 20
      img.data[o + 1] = v > 0 ? 190 : 0
      img.data[o + 2] = v > 0 ? 195 : 4
      img.data[o + 3] = Math.min(255, Math.abs(v) * 255 * (v > 0 ? 0.55 : 1.1))
    }
  ctx.putImageData(img, 0, 0)
  document.documentElement.style.setProperty('--cloth', `url(${c.toDataURL()})`)
}

const VERT = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}'
const FRAG = `precision highp float;
uniform vec2 res;uniform vec2 light;uniform float t;uniform float px;uniform sampler2D ink;uniform sampler2D hole;
float h(float n){return fract(sin(n*127.1)*43758.5453);}
float h2(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float ns(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+vec2(1,1)),f.x),f.y);}
void main(){
  vec2 uv=vec2(gl_FragCoord.x,res.y*px-gl_FragCoord.y)/px; vec2 q=uv/res;
  float m=texture2D(hole,q).a+(ns(uv*.011+t*.3)-.5)*.13;
  float open=smoothstep(.40,.415,m);
  if(open>.995){gl_FragColor=vec4(0.);return;}
  vec2 c=uv/2.6; vec2 id=floor(c); vec2 f=fract(c)-.5;
  float over=mod(id.x+id.y,2.);
  float slub=over>.5?h(id.x):h(id.y+57.);
  vec3 n=over>.5?vec3(f.x*1.5,f.y*.7,1.):vec3(f.x*.7,f.y*1.5,1.);
  n.xy+=(vec2(ns(uv*.012),ns(uv*.012+40.))-.5)*.55;
  float a=texture2D(ink,q).a;
  vec2 e=1.3/res; float ax=texture2D(ink,q+vec2(e.x,0.)).a-texture2D(ink,q-vec2(e.x,0.)).a; float ay=texture2D(ink,q+vec2(0.,e.y)).a-texture2D(ink,q-vec2(0.,e.y)).a;
  n=normalize(n);
  vec3 L=normalize(vec3(light-uv,330.)); float d=max(dot(n,L),0.);
  float fall=exp(-dot(light-uv,light-uv)/(res.x*res.x*.16));
  float sp=pow(max(dot(n,normalize(L+vec3(0.,0.,1.))),0.),26.);
  vec3 red=vec3(.40,.052,.098);
  vec3 col=red*(.50+.62*d+.32*fall)+vec3(.55,.20,.22)*sp*(.07+.24*fall)+red*(slub-.5)*.17;
  col*=1.-.34*smoothstep(.35,1.,length(q-.5)*1.25);
  vec3 foil=vec3(1.,.985,.985)*(.93+.07*d);
  col=mix(col,foil,a); col*=1.-.45*clamp(-(ax*.5+ay),0.,1.)*(1.-a);
  float lip=smoothstep(.375,.402,m); col+=vec3(.42,.12,.15)*lip*(1.-smoothstep(.402,.415,m)*.6); col*=1.-.28*smoothstep(.27,.38,m)*(1.-lip);
  float al=1.-open; gl_FragColor=vec4(col*al,al);
}`

export class ClothCover {
  private gl: WebGLRenderingContext
  private u: Record<string, WebGLUniformLocation | null> = {}
  private hole = document.createElement('canvas')
  private hctx: CanvasRenderingContext2D
  private raf = 0
  private w = 0
  private h = 0
  private px = 1
  private light = { x: 0, y: 0 }
  private p = { x: 0, y: 0, tx: 0, ty: 0, last: -1e9 }
  private still: boolean

  /** Throws when WebGL is missing; the caller then keeps the plain CSS cover. */
  constructor(private canvas: HTMLCanvasElement, private paint: (ctx: CanvasRenderingContext2D) => void, still: boolean) {
    const gl = canvas.getContext('webgl', { premultipliedAlpha: true, antialias: false })
    const hctx = this.hole.getContext('2d')
    if (!gl || !hctx) throw new Error('no webgl')
    this.gl = gl
    this.hctx = hctx
    this.still = still
    const prog = gl.createProgram()!
    for (const [type, src] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]] as const) {
      const s = gl.createShader(type)!
      gl.shaderSource(s, src)
      gl.compileShader(s)
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) ?? 'shader')
      gl.attachShader(prog, s)
    }
    gl.linkProgram(prog)
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error('link')
    gl.useProgram(prog)
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
    gl.enableVertexAttribArray(0)
    gl.bindAttribLocation(prog, 0, 'a')
    gl.vertexAttribPointer(gl.getAttribLocation(prog, 'a'), 2, gl.FLOAT, false, 0, 0)
    for (const k of ['res', 'light', 't', 'px', 'ink', 'hole']) this.u[k] = gl.getUniformLocation(prog, k)
    gl.uniform1i(this.u.ink, 0)
    gl.uniform1i(this.u.hole, 1)
    for (const unit of [0, 1]) {
      gl.activeTexture(gl.TEXTURE0 + unit)
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture())
      for (const [k, v] of [
        [gl.TEXTURE_MIN_FILTER, gl.LINEAR],
        [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
        [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE],
        [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
      ])
        gl.texParameteri(gl.TEXTURE_2D, k, v)
    }
  }

  resize() {
    const r = this.canvas.getBoundingClientRect()
    if (!r.width || !r.height) return
    const first = !this.w
    this.w = r.width
    this.h = r.height
    this.px = Math.min(window.devicePixelRatio, 1.5)
    this.canvas.width = Math.round(this.w * this.px)
    this.canvas.height = Math.round(this.h * this.px)
    this.gl.viewport(0, 0, this.canvas.width, this.canvas.height)
    this.hole.width = Math.ceil(this.w / 6)
    this.hole.height = Math.ceil(this.h / 6)
    if (first) {
      this.light = { x: this.w * 0.68, y: this.h * 0.3 }
      this.p = { ...this.p, x: this.w * 0.74, y: this.h * 0.45, tx: this.w * 0.74, ty: this.h * 0.45 }
    }
    const ink = document.createElement('canvas')
    const s = Math.min(window.devicePixelRatio, 2)
    ink.width = Math.round(this.w * s)
    ink.height = Math.round(this.h * s)
    const ctx = ink.getContext('2d')!
    ctx.scale(s, s)
    this.paint(ctx)
    this.gl.activeTexture(this.gl.TEXTURE0)
    this.gl.texImage2D(this.gl.TEXTURE_2D, 0, this.gl.RGBA, this.gl.RGBA, this.gl.UNSIGNED_BYTE, ink)
    if (!this.raf) this.draw(performance.now())
  }

  point(x: number, y: number) {
    this.p.tx = x
    this.p.ty = y
    this.p.last = performance.now()
  }

  private blob(x: number, y: number, r: number) {
    const g = this.hctx.createRadialGradient(x, y, 0, x, y, r)
    g.addColorStop(0, 'rgba(0,0,0,.34)')
    g.addColorStop(1, 'rgba(0,0,0,0)')
    this.hctx.fillStyle = g
    this.hctx.fillRect(x - r, y - r, r * 2, r * 2)
  }

  private draw = (now: number) => {
    const { gl, p, hctx, hole } = this
    if (!this.still) {
      const idle = now - p.last
      // Left alone, the opening wanders by itself so touch users see the page too.
      if (idle > 2600) {
        const a = now / 2600
        p.tx = this.w * (this.w < 700 ? 0.5 + 0.3 * Math.sin(a) : 0.77 + 0.13 * Math.sin(a))
        p.ty = this.h * (this.w < 700 ? 0.82 + 0.07 * Math.sin(a * 1.7) : 0.5 + 0.28 * Math.sin(a * 1.4))
      }
      const ox = p.x
      const oy = p.y
      const ease = idle > 2600 ? 0.02 : 0.2
      p.x += (p.tx - p.x) * ease
      p.y += (p.ty - p.y) * ease
      this.light.x += (p.tx - this.light.x) * 0.08
      this.light.y += (p.ty - this.light.y) * 0.08
      hctx.globalCompositeOperation = 'destination-out'
      hctx.fillStyle = 'rgba(0,0,0,.045)'
      hctx.fillRect(0, 0, hole.width, hole.height)
      hctx.globalCompositeOperation = 'source-over'
      const R = Math.min(170, this.w * 0.26) / 6
      const steps = Math.min(12, Math.ceil(Math.hypot(p.x - ox, p.y - oy) / 24) || 1)
      for (let i = 1; i <= steps; i++) this.blob((ox + ((p.x - ox) * i) / steps) / 6, (oy + ((p.y - oy) * i) / steps) / 6, R)
    }
    gl.activeTexture(gl.TEXTURE1)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, hole)
    gl.uniform2f(this.u.res, this.w, this.h)
    gl.uniform2f(this.u.light, this.light.x, this.light.y)
    gl.uniform1f(this.u.t, this.still ? 0 : now / 1000)
    gl.uniform1f(this.u.px, this.px)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
    if (this.raf) this.raf = requestAnimationFrame(this.draw)
  }

  play(on: boolean) {
    cancelAnimationFrame(this.raf)
    this.raf = 0
    if (on && !this.still) this.raf = requestAnimationFrame(this.draw)
  }
}
