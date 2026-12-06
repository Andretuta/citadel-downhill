// Run the game's own pose code on a fresh copy of the imported skin. Probe the
// visible sole, since reaching the ankle alone allows a boot to tip off a pedal.
// As a command: node verify_game_pose.mjs <rider.glb> <stats.json>
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { mkdtemp, rm, rmdir } from 'node:fs/promises'
import { spawnSync } from 'node:child_process'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { join, resolve } from 'node:path'
import { rolldown } from 'rolldown'
import { Raycaster, Vector3 } from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { clone } from 'three/addons/utils/SkeletonUtils.js'

// Node has no native ImageBitmap. Decode the embedded PNG with the same
// Pillow installation that assembles the review sheet.
globalThis.self ??= globalThis
globalThis.createImageBitmap ??= async blob => {
  const png = Buffer.from(await blob.arrayBuffer())
  const decode = spawnSync('python', ['-c',
    'import io,sys; from PIL import Image; sys.stdout.buffer.write(Image.open(io.BytesIO(sys.stdin.buffer.read())).convert("RGBA").tobytes())'
  ], { input: png, maxBuffer: 20*1024*1024 })
  const width = png.readUInt32BE(16), height = png.readUInt32BE(20)
  assert.equal(decode.status, 0, decode.stderr?.toString())
  assert.equal(decode.stdout.length, width*height*4)
  return {width, height, data: new Uint8Array(decode.stdout)}
}

/** Parse a rider GLB with the loader the game uses. */
export async function loadRider(path) {
  const model = readFileSync(path)
  const { scene } = await new GLTFLoader().parseAsync(
    model.buffer.slice(model.byteOffset, model.byteOffset + model.byteLength), '')
  return scene
}

export async function checkGamePose(imported, stats) {
  const folder = await mkdtemp(fileURLToPath(new URL('.game-pose-',import.meta.url)))
  const file = join(folder,'rider.mjs')
  let RiderView
  try {
    const source = new URL('../../src/render/objects/RiderView.ts',import.meta.url)
    const build = await rolldown({input:fileURLToPath(source),external:id=>id.startsWith('three')})
    try {
      await build.write({file,format:'esm'})
    } finally {
      await build.close()
    }
    RiderView = (await import(pathToFileURL(file))).RiderView
  } finally {
    await rm(file,{force:true})
    await rmdir(folder)
  }
  const scene = clone(imported), node = name=>scene.getObjectByName(name)
  const view = new RiderView({scene},{})
  view.root.updateMatrixWorld(true)
  const up = new Vector3(0,1,0)
  const sides = Object.entries(stats.rig.limbs).map(([side,spec])=>{
    const pedal = node('Pedal'+side), shoe = node('Boot'+side[0]+'Geometry')
    const start = pedal.getWorldPosition(new Vector3()).addScaledVector(up,-.02)
    const [hit] = new Raycaster(start,up,0,.1).intersectObject(shoe,true)
    assert.ok(hit,'missing visible outsole at spindle')
    return {pedal,shoe,contact:shoe.worldToLocal(hit.point.clone()),forearm:node('Forearm'+side[0]),spec}
  })
  const state = {x:0,y:0,z:0,pitch:0,heading:0,lean:0,wallRoll:0,speed:12,wheelSpin:0,
    trickYaw:0,trickPitch:0,trickRoll:0,trickFrame:0,trickFork:0}
  let soleError = 0, gripError = 0, poses = 0
  for (const tuck of [0,.5]) for (let crank=0;crank<=72;crank++) for (let steer=-20;steer<=20;steer++) {
    Object.assign(state,{tuck,pedalPhase:crank*Math.PI/36,steerAngle:steer*Math.PI/180})
    view.pose(state,{bail:0,banner:0,glide:0,time:0,verticalAccel:0},1/120)
    for (const {pedal,shoe,contact,forearm,spec} of sides) {
      const platform = pedal.getWorldPosition(new Vector3()).addScaledVector(up,stats.pedalPlatformTopAboveSpindle)
      soleError = Math.max(soleError,shoe.localToWorld(contact.clone()).distanceTo(platform))
      const grasp = forearm.localToWorld(new Vector3(...spec.gripInForearm))
      const bar = node('ForkGroup').localToWorld(new Vector3(...spec.gripInFork))
      gripError = Math.max(gripError,grasp.distanceTo(bar))
    }
    ++poses
  }
  assert.equal(poses,2*73*41)
  assert.ok(soleError<.00025 && gripError<.001,`Game contact: sole ${soleError}, grip ${gripError}`)
  // The game replaces every glTF material by name and picks its strand shader
  // by name plus the TANGENT attribute. The fibres must get that Marschner
  // shader, recognisable by its vertex stage (the width floor and the wind),
  // which no other rider material has. The liner under them exports its own
  // material, Rider_HairCap, which the game has no entry for and shades with
  // its dark fallback: it sits under the fibres and is not meant to read.
  const strands = {}
  const exported = name => {
    const mesh = imported.getObjectByName(name)
    assert.ok(mesh?.isMesh,'missing '+name)
    return mesh.material.name
  }
  assert.equal(exported('Rider_Hair'),'Rider_Hair','fibres export as '+exported('Rider_Hair'))
  assert.equal(exported('Rider_HairCap'),'Rider_HairCap','liner exports as '+exported('Rider_HairCap'))
  const fibres = node('Rider_Hair'), liner = node('Rider_HairCap')
  assert.ok(fibres.geometry.getAttribute('tangent'),'Rider_Hair lost its tangents')
  assert.equal(fibres.material.name,'Rider_Hair')
  assert.ok(fibres.material.colorNode && fibres.material.positionNode,'Rider_Hair did not get the strand shader')
  assert.equal(liner.material.name,'Rider_HairCap','liner is shaded as '+liner.material.name)
  assert.notEqual(liner.material,fibres.material,'liner shares the strand shader')
  assert.ok(!liner.material.positionNode,'liner got the strand vertex stage')
  strands.Rider_Hair = {exportedMaterial:'Rider_Hair',runtimeMaterial:fibres.material.name,marschnerStrandShader:true,
    vertices:fibres.geometry.getAttribute('position').count}
  strands.Rider_HairCap = {exportedMaterial:'Rider_HairCap',runtimeMaterial:liner.material.name,marschnerStrandShader:false,
    runtime:'dark fallback for an unknown material name',vertices:liner.geometry.getAttribute('position').count}
  return {engine:'RiderView.pose',poses,tuck:[0,.5],maximumSoleErrorMetres:soleError,
    maximumGripErrorMetres:gripError,strandShader:strands}
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [glb, statsPath] = process.argv.slice(2)
  assert.ok(glb && statsPath, 'usage: node verify_game_pose.mjs <rider.glb> <stats.json>')
  const result = await checkGamePose(await loadRider(glb), JSON.parse(readFileSync(statsPath,'utf8')))
  console.log(JSON.stringify({candidate:glb,...result}))
}
