/** Load the staged GLBs with the installed Three.js GLTFLoader in a fresh Edge WebGPU context.
 * Each GLB is read once in Node and hashed; the page hashes the exact bytes it parses and draws,
 * so webgpu.json can be tied to stats.json by SHA-256 at final layout. */
import { chromium } from 'playwright-core';
import { createHash } from 'node:crypto';
import { readFile, readdir, writeFile, mkdir } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here=dirname(fileURLToPath(import.meta.url));
const out=resolve(here,'v7');
const three=resolve(here,'../../node_modules/three');
const scratch=resolve(out,'.work');
await mkdir(scratch,{recursive:true});
const names=(await readdir(out)).filter(n=>n.endsWith('.glb')).sort();
const glbs=new Map();
for(const name of names) {
  const bytes=await readFile(resolve(out,name));
  glbs.set(name,{bytes,sha256:createHash('sha256').update(bytes).digest('hex')});
}
const ctx=await chromium.launchPersistentContext(resolve(scratch,'edge-smoke'),{
  executablePath:process.env.EDGE_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  headless:true, args:['--enable-unsafe-webgpu','--enable-gpu','--ignore-gpu-blocklist','--enable-features=WebGPU'],
});
try {
  const page=await ctx.newPage();
  const errors=[];
  page.on('pageerror',e=>errors.push(String(e)));
  page.on('console',e=>{ if(e.type()==='error') errors.push(e.text()); });
  await page.route('https://kit.invalid/**',async route=>{
    const path=new URL(route.request().url()).pathname;
    if(path==='/') return route.fulfill({contentType:'text/html',body:'<link rel="icon" href="data:,"><script type="importmap">{"imports":{"three":"/build/three.webgpu.js","three/webgpu":"/build/three.webgpu.js","three/tsl":"/build/three.tsl.js"}}</script>'});
    const glb=path.startsWith('/v7/') && glbs.get(path.slice(4));
    if(glb) return route.fulfill({contentType:'model/gltf-binary',body:glb.bytes});
    if(!path.startsWith('/build/') && !path.startsWith('/examples/')) return route.abort();
    await route.fulfill({contentType:'text/javascript',body:await readFile(resolve(three,path.slice(1)))});
  });
  await page.goto('https://kit.invalid/');
  const result=await page.evaluate(async names=>{
    const T=await import('three');
    const {GLTFLoader}=await import('/examples/jsm/loaders/GLTFLoader.js');
    const loader=new GLTFLoader();
    const size=64;
    const renderer=new T.WebGPURenderer({antialias:false});renderer.setSize(size,size);await renderer.init();
    if(!renderer.backend.isWebGPUBackend) throw Error('WebGPU backend unavailable');
    renderer.setClearColor(0x000000,0);
    const target=new T.RenderTarget(size,size);
    const device=renderer.backend.device;
    device.pushErrorScope('validation');
    const assets={};
    for(const name of names) {
      const scene=new T.Scene();
      const bytes=await (await fetch('/v7/'+name)).arrayBuffer();
      const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
      const sha256=[...digest].map(b=>b.toString(16).padStart(2,'0')).join('');
      const gltf=await loader.parseAsync(bytes,'/v7/');
      scene.add(gltf.scene,new T.HemisphereLight(0xffffff,0x46564a,2.1));
      let tris=0;
      const maps=new Set();
      gltf.scene.traverse(o=>{
        if(!o.isMesh) return;
        const g=o.geometry, m=o.material;
        if(!g.getAttribute('color') || !g.getAttribute('_wind')) throw Error(name+' attribute contract');
        for(const t of [m.map,m.normalMap,...(m.name==='Fortress_Moss'?[]:[m.aoMap,m.roughnessMap])]){
          if(!t?.image?.width) throw Error(name+' missing PBR texture on '+m.name);
          maps.add(t.image.width+'x'+t.image.height);
        }
        tris+=g.index.count/3;
      });
      const camera=new T.PerspectiveCamera(35,1,.1,300);
      camera.position.set(-35,24,33);camera.lookAt(0,5,0);
      renderer.setRenderTarget(target);
      renderer.render(scene,camera);
      const drawn=renderer.info.render.triangles;
      const pixels=await renderer.readRenderTargetPixelsAsync(target,0,0,size,size);
      renderer.setRenderTarget(null);
      let covered=0;
      for(let i=3;i<size*size*4;i+=4) if(pixels[i]) covered++;
      if(!drawn || !covered) throw Error(name+' drew nothing');
      await device.queue.onSubmittedWorkDone();
      assets[name]={sha256,bytes:bytes.byteLength,triangles:tris,drawn_triangles:drawn,
        pixel_coverage:+(covered/(size*size)).toFixed(4),texture_sizes:[...maps].sort()};
      gltf.scene.traverse(o=>{
        if(!o.isMesh) return; o.geometry.dispose();
        for(const t of Object.values(o.material)) if(t?.isTexture) t.dispose();
        o.material.dispose();
      });
    }
    const error=await device.popErrorScope();
    if(error) throw Error(error.message);
    target.dispose();
    renderer.dispose();
    return {three_revision:T.REVISION,backend:'WebGPU',readback:`${size}x${size} RGBA8, alpha>0 counted as drawn`,assets};
  },names);
  if(errors.length) throw Error(errors.join('\n'));
  for(const [name,{sha256}] of glbs)
    if(result.assets[name]?.sha256!==sha256) throw Error(`${name}: page drew ${result.assets[name]?.sha256}, disk has ${sha256}`);
  result.browser=await ctx.browser().version();
  result.validation_errors=errors;
  await writeFile(resolve(scratch,'webgpu.json'),JSON.stringify(result,null,2));
  console.log('WebGPU loader verified',names.length,'GLBs with Three',result.three_revision);
} finally {
  await ctx.close();
}
