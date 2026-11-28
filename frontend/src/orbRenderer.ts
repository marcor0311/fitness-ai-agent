import defaults from './orb-params.json';

/*
 * Glass orb. One WebGL fragment shader draws an exact circle; everything inside is light:
 * soft colour fields from domain-warped noise sampled on a slowly turning sphere (so it reads
 * as volume), a crescent of light around a drifting core, warm accents on its flank, a fresnel
 * edge, a realistic rim (white in light mode, black in dark mode), and animated film grain. Transparent canvas
 * (premultiplied alpha). Purely ambient: it animates on its own and ignores the pointer.
 */
export type OrbParams = {
  /** deep, body, light, warm accent */
  colors: [string, string, string, string];
  coreOffset: number;
  crescentReach: number;
  crescentWidth: number;
  speed: number;
  sway: number;
  spin: number;
  flow: number;
  lightDrift: number;
  pulse: number;
  size: number;
  warmLight: number;
  rim: number;
  exposure: number;
  grain: number;
};

export const ORB_DEFAULTS = defaults as OrbParams;

export const ORB_PALETTES: Record<string, OrbParams['colors']> = {
  Ice: ['#1b2f73', '#3c8fd4', '#d5ecf3', '#e6b5ef'],
  Cobalt: ['#0f1a86', '#2b47e6', '#e6ecff', '#ff8f66'],
  Aqua: ['#073f4b', '#109e9f', '#d9f6f1', '#ffb894'],
  Violet: ['#260f73', '#6a3ef0', '#eee5ff', '#ff9bd2'],
  Mono: ['#191c23', '#5e6674', '#eef1f5', '#c6ccd8'],
};

type Motion = Pick<OrbParams, 'speed' | 'sway' | 'spin' | 'flow' | 'lightDrift' | 'pulse'>;
export const ORB_MOTION: Record<string, Motion> = {
  Calm: { speed: 0.28, sway: 1.1, spin: 0, flow: 1, lightDrift: 0.5, pulse: 0.4 },
  Original: { speed: 0.47, sway: 1.9, spin: 0, flow: 1.2, lightDrift: 0.89, pulse: 0.74 },
  Lively: { speed: 0.8, sway: 2.6, spin: 0.4, flow: 1.45, lightDrift: 1.3, pulse: 1 },
};

const VERTEX = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}';

const FRAGMENT = `
precision highp float;
uniform vec2 R;uniform float T;uniform float DK;uniform float SEED;
uniform vec3 CD;uniform vec3 CB;uniform vec3 CL;uniform vec3 CA;
uniform vec2 CORE;uniform float REACH;uniform float WIDTH;uniform float FLOW;uniform float SWAY;uniform float SPIN;
uniform float BREATH;uniform float WARM;uniform float RIM;uniform float EXPO;uniform float GRAIN;uniform float SIZE;

// 3D simplex noise: Ian McEwan, Ashima Arts (MIT).
vec3 mod289(vec3 x){return x-floor(x*(1./289.))*289.;}
vec4 mod289(vec4 x){return x-floor(x*(1./289.))*289.;}
vec4 permute(vec4 x){return mod289(((x*34.)+1.)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1./6.,1./3.);const vec4 D4=vec4(0.,.5,1.,2.);
  vec3 i=floor(v+dot(v,C.yyy));vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz);vec3 l=1.-g;vec3 i1=min(g.xyz,l.zxy);vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx;vec3 x2=x0-i2+C.yyy;vec3 x3=x0-D4.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.,i1.z,i2.z,1.))+i.y+vec4(0.,i1.y,i2.y,1.))+i.x+vec4(0.,i1.x,i2.x,1.));
  vec3 ns=.142857142857*D4.wyz-D4.xzx;
  vec4 j=p-49.*floor(p*ns.z*ns.z);
  vec4 x_=floor(j*ns.z);vec4 y_=floor(j-7.*x_);
  vec4 x=x_*ns.x+ns.yyyy;vec4 y=y_*ns.x+ns.yyyy;vec4 h=1.-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy);vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.+1.;vec4 s1=floor(b1)*2.+1.;vec4 sh=-step(h,vec4(0.));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy;vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x);vec3 p1=vec3(a0.zw,h.y);vec3 p2=vec3(a1.xy,h.z);vec3 p3=vec3(a1.zw,h.w);
  vec4 nm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=nm.x;p1*=nm.y;p2*=nm.z;p3*=nm.w;
  vec4 m=max(.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.);m=m*m;
  return 42.*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}
float hash(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
mat2 rot(float a){float c=cos(a),s=sin(a);return mat2(c,-s,s,c);}

float fbm(vec3 p){return .75*snoise(p)+.12*snoise(p*1.9+vec3(1.7,9.2,3.1));}

void main(){
  float span=2.04/SIZE;
  vec2 u=(gl_FragCoord.xy-.5*R)/min(R.x,R.y)*span;
  float r=length(u),px=span/min(R.x,R.y);
  float cov=1.-smoothstep(1.-px*1.5,1.,r);
  if(cov<=0.){gl_FragColor=vec4(0.);return;}
  float grain=hash(gl_FragCoord.xy+SEED*vec2(113.,71.))-.5;
  float ang=atan(u.y,u.x);
  float z0=sqrt(max(1.-r*r,0.));

  // Soft colour fields sampled on a slowly turning sphere so they wrap around a volume.
  vec3 n=vec3(u,z0);
  n.xz=rot(T*SPIN*.35+sin(T*.31)*SWAY*.16)*n.xz;
  n.yz=rot(sin(T*.23+1.3)*SWAY*.1)*n.yz;
  vec3 q=n*FLOW*.32;
  vec2 w=vec2(fbm(q+vec3(0.,0.,T*.16)),fbm(q+vec3(5.2,1.3,-T*.13)));
  float f=fbm(q+vec3(w*.8,T*.09));
  float h=fbm(q*.9-vec3(w.yx*.7,0.)+vec3(3.,0.,T*.07));

  vec3 col=CB;
  col=mix(col,CD,smoothstep(-.1,.45,f)*.9);
  col=mix(col,CL,smoothstep(.2,.8,-f)*.5);
  col=mix(col,CA,smoothstep(.3,.85,h)*WARM*.42);

  // Crescent of light around the drifting core, warm accent on its inner flank.
  vec2 cp=u-CORE+.22*vec2(h,f);
  float d=length(cp)-REACH;
  float band=exp(-pow(d/max(WIDTH,.02),2.)*1.4)*(1.+BREATH);
  float swirl=.5+.5*sin(atan(cp.y,cp.x)*3.+T*.5+h*2.);
  col=mix(col,CL,clamp(band*(.7+.3*swirl),0.,1.)*.78);
  float flank=exp(-pow((d+WIDTH*.95)/(WIDTH*.7),2.))*(1.-swirl*.5);
  col=mix(col,CA,clamp(flank,0.,1.)*WARM*.45);
  col=mix(col,mix(CL,vec3(1.),.4),exp(-dot(u-CORE,u-CORE)*16.)*.35);

  // Glass: soft edge tint, gentle volume light, faint reflection arc and a white outline.
  float fr=pow(1.-z0,3.2);
  col=mix(col,mix(CL,CA,.4+.25*sin(ang*2.+T*.2)),fr*(.2+RIM*.7));
  col*=.92+.12*dot(normalize(vec3(-.45,.55,.7)),vec3(u,z0));
  float arc=smoothstep(.016,0.,abs(r-.93))*smoothstep(.75,.1,abs(ang-2.15));
  col=mix(col,vec3(1.),arc*.28);
  col*=EXPO*1.04;
  col+=grain*GRAIN*.55;
  // Realistic rim: white in light mode, black in dark mode. Soft inward falloff, stronger
  // where the light hits (upper left), plus a fine glass highlight just inside it.
  float edge=1.-px*1.5,rw=.012+RIM*.02;
  float lit=.6+.4*dot(normalize(u+1e-4),normalize(vec2(-.6,.8)));
  float rimT=pow(smoothstep(edge-rw*2.4,edge,r),2.2);
  col=mix(col,mix(vec3(1.),vec3(0.),DK),rimT*mix(.55+.45*lit,.55+.4*(1.-lit*.5),DK));
  col=mix(col,vec3(1.),smoothstep(px*1.5+.004,0.,abs(r-(edge-rw*1.7)))*.22*lit);
  gl_FragColor=vec4(clamp(col,0.,1.),1.)*cov;
}`;

export type OrbHandle = {
  set(params: Partial<OrbParams>): void;
  setDark(dark: boolean): void;
  setPaused(paused: boolean): void;
  destroy(): void;
};

const hex = (value: string): [number, number, number] => {
  const n = parseInt(value.replace('#', ''), 16);
  return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255];
};

/** Mounts the orb into a sized element. Returns null when WebGL is unavailable. */
export function createLiquidOrb(host: HTMLElement, options: { params?: OrbParams; dprCap?: number; dark?: boolean } = {}): OrbHandle | null {
  const canvas = document.createElement('canvas');
  canvas.style.cssText = 'display:block;width:100%;height:100%;pointer-events:none';
  const gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: true, antialias: false });
  if (!gl) return null;
  const compile = (type: number, source: string) => {
    const shader = gl.createShader(type)!;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader) ?? 'shader');
    return shader;
  };
  const program = gl.createProgram()!;
  try {
    gl.attachShader(program, compile(gl.VERTEX_SHADER, VERTEX));
    gl.attachShader(program, compile(gl.FRAGMENT_SHADER, FRAGMENT));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error('link');
  } catch {
    return null;
  }
  gl.useProgram(program);
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const attr = gl.getAttribLocation(program, 'a');
  gl.enableVertexAttribArray(attr);
  gl.vertexAttribPointer(attr, 2, gl.FLOAT, false, 0, 0);
  const U = Object.fromEntries(['R', 'T', 'DK', 'SEED', 'CD', 'CB', 'CL', 'CA', 'CORE', 'REACH', 'WIDTH', 'FLOW', 'SWAY', 'SPIN',
    'BREATH', 'WARM', 'RIM', 'EXPO', 'GRAIN', 'SIZE'].map(k => [k, gl.getUniformLocation(program, k)]));
  host.appendChild(canvas);

  let params: OrbParams = { ...(options.params ?? ORB_DEFAULTS) };
  let darkTarget = options.dark ? 1 : 0, dark = darkTarget, paused = false;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

  const resize = () => {
    const dpr = Math.min(devicePixelRatio || 1, options.dprCap ?? 2);
    canvas.width = Math.max(1, Math.round(host.clientWidth * dpr));
    canvas.height = Math.max(1, Math.round(host.clientHeight * dpr));
    gl.viewport(0, 0, canvas.width, canvas.height);
  };
  resize();
  const sized = new ResizeObserver(resize);
  sized.observe(host);

  let frame = 0, visible = true, last = performance.now(), time = 7, seed = 0;
  const seen = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; });
  seen.observe(host);
  const tick = (now: number) => {
    frame = requestAnimationFrame(tick);
    const dt = Math.min((now - last) / 1000, 1 / 20);
    last = now;
    if (!visible) return;
    time += paused ? 0 : dt * params.speed * (reduced ? 0.2 : 1);
    if (!paused && !reduced) seed = (seed + 1) % 997;
    dark += (darkTarget - dark) * (1 - Math.exp(-dt * 4));
    // The crescent's core drifts slowly around its offset.
    const a = 2.3 + time * params.lightDrift * 0.55;

    const [cd, cb, cl, ca] = params.colors.map(hex);
    gl.uniform2f(U.R, canvas.width, canvas.height);
    gl.uniform1f(U.T, time);
    gl.uniform1f(U.DK, dark);
    gl.uniform1f(U.SEED, seed);
    gl.uniform3fv(U.CD, cd); gl.uniform3fv(U.CB, cb); gl.uniform3fv(U.CL, cl); gl.uniform3fv(U.CA, ca);
    gl.uniform2f(U.CORE, Math.cos(a) * params.coreOffset, Math.sin(a) * params.coreOffset * 0.8);
    gl.uniform1f(U.REACH, params.crescentReach);
    gl.uniform1f(U.WIDTH, params.crescentWidth);
    gl.uniform1f(U.FLOW, params.flow);
    gl.uniform1f(U.SWAY, params.sway);
    gl.uniform1f(U.SPIN, params.spin);
    gl.uniform1f(U.BREATH, params.pulse * 0.22 * Math.sin(time * 2.2));
    gl.uniform1f(U.WARM, params.warmLight);
    gl.uniform1f(U.RIM, params.rim);
    gl.uniform1f(U.EXPO, params.exposure);
    gl.uniform1f(U.GRAIN, params.grain);
    gl.uniform1f(U.SIZE, params.size);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
  frame = requestAnimationFrame(tick);

  return {
    set(next) { params = { ...params, ...next }; },
    setDark(next) { darkTarget = next ? 1 : 0; },
    setPaused(next) { paused = next; },
    destroy() {
      cancelAnimationFrame(frame);
      sized.disconnect();
      seen.disconnect();
      gl.deleteBuffer(buffer);
      gl.deleteProgram(program);
      gl.getExtension('WEBGL_lose_context')?.loseContext();
      canvas.remove();
    },
  };
}
