// Run from test_reproject.py. The page is a local file in the review's temporary directory.
import { chromium } from 'playwright-core';
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const temp = resolve(process.argv[2]);
const meta = JSON.parse(readFileSync(join(here, 'citadel_impostor_data.json')));
const review = meta.review;
const n = meta.cell_px;
const num = n => n.toFixed(9);
const v3 = a => 'vec3f(' + a.map(num).join(',') + ')';
const radians = a => a*Math.PI/180;
const a = radians(review.azimuth_deg), e = radians(review.elevation_deg);
const right = [Math.cos(a), 0, -Math.sin(a)];
const up = [-Math.sin(a)*Math.sin(e), Math.cos(e), -Math.cos(a)*Math.sin(e)];
const outward = [Math.sin(a)*Math.cos(e), Math.sin(e), Math.cos(a)*Math.cos(e)];

function gridCoord(value, axis) {
  if (value < axis[0] || value > axis.at(-1)) throw Error('Review camera outside the cone');
  const f = (value-axis[0])*(axis.length-1)/(axis.at(-1)-axis[0]);
  const base = Math.min(Math.floor(f), axis.length-2);
  return [base, f-base];
}
const [col, x] = gridCoord(review.azimuth_deg, meta.azimuth_deg);
const [row, y] = gridCoord(review.elevation_deg, meta.elevation_deg);
const triangle = x+y < 1
  ? [[0,0,1-x-y], [1,0,x], [0,1,y]]
  : [[1,0,1-y], [0,1,1-x], [1,1,x+y-1]];
const views = triangle.map(([dx,dy,w]) => {
  const v = meta.views[(row+dy)*4+col+dx];
  return 'Capture(' + [v3(v.right),v3(v.up),v3(v.outward),
    'vec2f('+v.offset.map(num)+')', num(v.width), 'vec2i('+v.tile+')', num(w)].join(',') + ')';
});

// Enclose the covered texels of each selected source band between its nearest
// and farthest occupied depths. Project the eight corners of that box through
// the real perspective camera, then union its bounds into eight target strips.
const dot = (a,b) => a.reduce((sum,v,i)=>sum+v*b[i],0);
function cutoutVertices() {
  const bands = Array.from({length:8},()=>[1,0]);
  for (const [dx,dy] of triangle) {
    const v = meta.views[(row+dy)*4+col+dx];
    for (const [i,interval] of v.strip_intervals.entries()) {
      if (!interval) continue;
      const bounds = [Infinity,Infinity,-Infinity,-Infinity];
      for (const u of [interval[0]-2/n,interval[1]+2/n]) {
        for (const t of [i/8-2/n,(i+1)/8+2/n]) {
          for (const z of [v.strip_depth_range[i][0]-.005,v.strip_depth_range[i][1]+.005]) {
            const p = v.right.map((_,k)=>v.right[k]*(v.offset[0]+(u-.5)*v.width)
              +v.up[k]*(v.offset[1]+(.5-t)*v.width)+v.outward[k]*(1-2*z)*meta.radius);
            const scale = review.distance / (review.distance-dot(p,outward)) / review.plane_width;
            const sx = .5 + dot(p,right)*scale, sy = .5 - dot(p,up)*scale;
            bounds[0]=Math.min(bounds[0],sx); bounds[2]=Math.max(bounds[2],sx);
            bounds[1]=Math.min(bounds[1],sy); bounds[3]=Math.max(bounds[3],sy);
          }
        }
      }
      for (const [j,band] of bands.entries()) {
        if (bounds[3] < j/8 || bounds[1] > (j+1)/8) continue;
        band[0]=Math.min(band[0],Math.max(0,bounds[0]));
        band[1]=Math.max(band[1],Math.min(1,bounds[2]));
      }
    }
  }
  const positions = [];
  let area = 0;
  for (const [i,[lo,hi]] of bands.entries()) {
    if (hi<=lo) continue;
    const left=2*lo-1, right=2*hi-1, top=1-i/4, bottom=top-.25;
    positions.push(left,bottom,0,right,bottom,0,right,top,0, left,bottom,0,right,top,0,left,top,0);
    area += (hi-lo)/8;
  }
  return {positions, area};
}
const constants = [
  'const VIEWS = array<Capture,3>('+views.join(',')+');',
  'const CELL: i32 = '+n+';', 'const MISS: f32 = 1e9;',
  ...Object.entries({RADIUS:meta.radius,DISTANCE:review.distance,PLANE_WIDTH:review.plane_width,
    OUTPUT_SIZE:review.resolution}).map(([k,v])=>'const '+k+' = '+num(v)+';'),
  ...Object.entries({VIEW_RIGHT:right,VIEW_UP:up,VIEW_OUT:outward,SUN:review.sun,
    AMBIENT:review.ambient,KEY:review.key}).map(([k,v])=>'const '+k+' = '+v3(v)+';')
].join('\n');
const shader = readFileSync(join(here,'reproject.wgsl'),'utf8').replace('/* REVIEW_CONSTANTS */',constants);
const modules = pathToFileURL(resolve(here,'../../../node_modules/three/build')).href + '/';
const pageFile = join(temp, 'gpu.html');
writeFileSync(pageFile, '<!doctype html><meta charset="utf-8"><title>Citadel reprojection test</title>'
  + '<script type="importmap">'+JSON.stringify({imports:{three:modules+'three.webgpu.js'}})+'</script>');
const browser = await chromium.launch({
  executablePath: process.env.EDGE_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  headless: true, args: ['--allow-file-access-from-files','--enable-gpu','--enable-unsafe-webgpu',
                         '--ignore-gpu-blocklist','--disable-background-timer-throttling'],
});
try {
  const page = await browser.newPage();
  const errors = [];
  page.on('console', m => { if (m.type()==='error') { errors.push(m.text()); console.error(m.text()); } });
  await page.exposeFunction('saveResult', (name, b64) => {
    if (!['naive','parallax','naive128','parallax128','mesh128'].includes(name)) throw Error('Unknown output');
    writeFileSync(join(temp, name+'.f16'), Buffer.from(b64, 'base64'));
  });
  await page.goto(pathToFileURL(pageFile).href);
  const deviceInfo = await page.evaluate(async ({modules, shader, n, size, glbUrl, meta, outward, cutout}) => {
    const T = await import(modules+'three.webgpu.js');
    const { wgslFn, wgsl, screenCoordinate, texture, sampler, bool, vec4, positionGeometry } = await import(modules+'three.tsl.js');
    const renderer = new T.WebGPURenderer({ antialias:false, powerPreference:'high-performance', trackTimestamp:true });
    await renderer.init();
    if (!renderer.backend.isWebGPUBackend) throw Error('WebGPU backend required');
    const device = renderer.backend.device;
    const validation = [];
    device.addEventListener('uncapturederror', e=>validation.push(e.error.message));
    const info = device.adapterInfo;
    if (!info || info.isFallbackAdapter || info.vendor !== 'nvidia') {
      throw Error('Expected a hardware NVIDIA WebGPU adapter, got '+info?.vendor);
    }
    renderer.setSize(size, size, false);
    async function atlas(filename, type, ArrayType, colorSpace) {
      const response = await fetch(filename);
      const bytes = await response.arrayBuffer();
      const tex = new T.DataTexture(new ArrayType(bytes), n*4, n*4, T.RGBAFormat, type);
      tex.colorSpace = colorSpace;
      tex.minFilter = tex.magFilter = T.LinearFilter;
      tex.generateMipmaps = false;
      tex.needsUpdate = true;
      return texture(tex);
    }
    const color = await atlas('albedo.u8',T.UnsignedByteType,Uint8Array,T.SRGBColorSpace);
    const geometry = await atlas('geometry.f16',T.HalfFloatType,Uint16Array,T.NoColorSpace);
    const run = wgslFn(
      'fn runReview(c: texture_2d<f32>, g: texture_2d<f32>, s: sampler, pixel: vec2f, corrected: bool) -> vec4f { return compareImpostor(c,g,s,pixel,corrected); }',
      [wgsl(shader)]
    );
    async function medianGpuMs(draw) {
      if (!renderer.backend.trackTimestamp) return null;
      await renderer.resolveTimestampsAsync();
      const samples = [];
      for (let i=0; i<15; i++) {
        draw();
        const ms = await renderer.resolveTimestampsAsync();
        if (i>=4) samples.push(ms);
      }
      return samples.sort((a,b)=>a-b)[5];
    }
    const timings = {};
    const stripGeometry = new T.BufferGeometry();
    stripGeometry.setAttribute('position',new T.Float32BufferAttribute(cutout.positions,3));
    const stripCamera = new T.OrthographicCamera(-1,1,1,-1,.01,2);
    const target = new T.RenderTarget(size,size,{type:T.HalfFloatType,depthBuffer:true});
    for (const side of [size,128]) {
      target.setSize(side,side);
      renderer.setRenderTarget(target);
      for (const name of ['naive','parallax']) {
        const mat = new T.NodeMaterial();
        mat.fragmentNode = run(color, geometry, sampler(color), screenCoordinate.mul(size/side), bool(name==='parallax'));
        mat.depthTest = mat.depthWrite = false;
        const quad = new T.QuadMesh(mat);
        quad.render(renderer);
        let raw = await renderer.readRenderTargetPixelsAsync(target,0,0,side,side);
        if (name==='parallax') {
          if (side===128) timings.parallax_full_quad = await medianGpuMs(()=>quad.render(renderer));
          mat.vertexNode = vec4(positionGeometry.xy,0,1);
          const strips = new T.Mesh(stripGeometry,mat);
          strips.frustumCulled = false;
          const draw = ()=>renderer.render(strips,stripCamera);
          renderer.setClearColor(0x000000,0);
          draw();
          const clipped = await renderer.readRenderTargetPixelsAsync(target,0,0,side,side);
          if (raw.some((word,index)=>clipped[index]!==word)) throw Error('Cutout clipped a contributing pixel');
          raw = clipped;
          if (side===128) timings.parallax = await medianGpuMs(draw);
        } else if (side===128) {
          timings.naive = await medianGpuMs(()=>quad.render(renderer));
        }
        const bytes = new Uint8Array(raw.buffer,raw.byteOffset,raw.byteLength);
        let binary = '';
        for (let i=0; i<bytes.length; i+=16384) binary += String.fromCharCode(...bytes.subarray(i,i+16384));
        await window.saveResult(name+(side===128?'128':''),btoa(binary));
        mat.dispose();
      }
    }
    // Isolated mesh draw for scale: the stock glTF materials, not the game's TSL scene.
    const {GLTFLoader} = await import(new URL('../examples/jsm/loaders/GLTFLoader.js',modules));
    const gltf = await new GLTFLoader().loadAsync(glbUrl);
    const scene = new T.Scene();
    scene.add(gltf.scene,new T.AmbientLight(0xffffff,0.4));
    const sun = new T.DirectionalLight(0xffffff,1.4);
    sun.position.fromArray(meta.review.sun);
    scene.add(sun);
    const center = new T.Vector3().fromArray(meta.center);
    const fov = 2*Math.atan(meta.review.plane_width/(2*meta.review.distance))*180/Math.PI;
    const camera = new T.PerspectiveCamera(fov,1,1,meta.review.distance*2);
    camera.position.fromArray(outward).multiplyScalar(meta.review.distance).add(center);
    camera.lookAt(center);
    await renderer.compileAsync(scene,camera);
    renderer.info.reset();
    renderer.render(scene,camera);
    const meshTriangles = renderer.info.render.triangles;
    const meshDraws = renderer.info.render.drawCalls;
    if (meshTriangles !== meta.source_triangles) throw Error('Mesh benchmark missed triangles: '+meshTriangles);
    const meshRaw = await renderer.readRenderTargetPixelsAsync(target,0,0,128,128);
    const alpha = new Uint16Array(128*128);
    for (let i=0;i<alpha.length;i++) alpha[i] = meshRaw[i*4+3];
    await window.saveResult('mesh128',btoa(String.fromCharCode(...new Uint8Array(alpha.buffer))));
    timings.glb = await medianGpuMs(()=>renderer.render(scene,camera));
    if (validation.length) throw Error(validation.join('\n'));
    const result = {vendor:info.vendor, architecture:info.architecture, description:info.description,
      three:T.REVISION, median_gpu_ms_at_128:timings, cutout_screen_fraction:cutout.area,
      mesh_triangles:meshTriangles, mesh_draws:meshDraws};
    renderer.dispose();
    return result;
  }, {modules,shader,n,size:review.resolution,meta,outward,cutout:cutoutVertices(),
    glbUrl:pathToFileURL(process.env.IMPOSTOR_SOURCE || resolve(here,'../../../public/assets/models/citadel.glb')).href});
  if (errors.length) throw Error(errors.join('\n'));
  writeFileSync(join(temp,'device.json'),JSON.stringify({...deviceInfo,triangle:triangle.map(([dx,dy,w])=>[col+dx,row+dy,w])}));
} finally {
  await browser.close();
}
