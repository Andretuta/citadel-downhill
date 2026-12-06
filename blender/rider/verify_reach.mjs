// Exercise the exported skin and named pivots with the same public Three.js API
// used by the game. Blender supplies its measured joint positions on stdin.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { DoubleSide, Quaternion, Raycaster, Vector3 } from 'three'
import { checkGamePose, loadRider } from './verify_game_pose.mjs'

// As a command: node verify_reach.mjs <rider.glb> < stats.json
const stats = JSON.parse(readFileSync(0, 'utf8'))
const scene = await loadRider(process.argv[2])
const gamePose = await checkGamePose(scene,stats)
const v = a => new Vector3(...a)
const X = v([1, 0, 0])
const axis = v(stats.steeringAxisLocal)
const node = name => {
  const found = scene.getObjectByName(name)
  assert.ok(found, name)
  return found
}
const position = object => object.getWorldPosition(new Vector3())
const skin = []
scene.traverse(object => { if (object.isSkinnedMesh) skin.push(object) })
assert.ok(skin.length > 0)
scene.updateMatrixWorld(true)
const hair = node('Rider_Hair')
const cap = node('Rider_HairCap')
assert.equal(hair.parent.name, 'Head')
assert.equal(cap.parent.name, 'Head')
assert.equal(hair.material.alphaTest,0)
assert.equal(hair.material.transparent,false)
assert.equal(hair.material.side,DoubleSide)
// The strands carry their pigment in COLOR_0 and the shader, not in a map.
assert.ok(!hair.material.map && !hair.material.normalMap,'strands still carry a lock map')
// Strand ribbons: UV0 = (edge 0/1, t), COLOR_0 = (occlusion, t, tone), unit
// TANGENT from root to tip and NORMAL out of the scalp. The cap shares the contract.
const lockAttributes = {}
for (const [name,mesh] of [['locks',hair],['cap',cap]]) {
  const attr = mesh.geometry.attributes
  for (const key of ['color','uv','tangent','normal']) assert.ok(attr[key],name+' lacks '+key)
  const ids = new Set()
  let minG=1,maxG=0,minU=1,maxU=0,minAO=1
  for (let i=0;i<attr.color.count;i++) {
    const ao=attr.color.getX(i), t=attr.color.getY(i), id=attr.color.getZ(i)
    assert.ok(ao>0 && ao<=1 && t>=0 && t<=1 && id>=0 && id<=1,name+' vertex data out of range')
    if (name==='locks') assert.ok(Math.abs(attr.uv.getY(i)-t)<.004,'lock root-to-tip disagrees with UV0')
    ids.add(Math.round(id*1e4))
    minG=Math.min(minG,t); maxG=Math.max(maxG,t)
    minU=Math.min(minU,attr.uv.getX(i)); maxU=Math.max(maxU,attr.uv.getX(i))
    minAO=Math.min(minAO,ao)
  }
  assert.ok(minU>=0 && maxU<=1,name+' UV0 leaves the unit width')
  // Every triangle with a clear root-to-tip run must carry a tangent that follows it.
  const index=mesh.geometry.index
  const a=new Vector3(), b=new Vector3(), run=new Vector3(), tangent=new Vector3()
  let checked=0, aligned=0, least=1
  for (let f=0; f<index.count; f+=3) {
    let best=0, from=-1, to=-1
    for (let k=0;k<3;k++) for (let j=0;j<3;j++) {
      const p=index.getX(f+k), q=index.getX(f+j)
      const dv=attr.uv.getY(q)-attr.uv.getY(p), du=Math.abs(attr.uv.getX(q)-attr.uv.getX(p))
      if (dv>best && du<.01) { best=dv; from=p; to=q }
    }
    if (from<0 || name==='cap') continue
    a.fromBufferAttribute(attr.position,from)
    b.fromBufferAttribute(attr.position,to)
    if (a.distanceTo(b)<1e-5) continue
    run.subVectors(b,a).normalize()
    tangent.fromBufferAttribute(attr.tangent,from)
    const d=tangent.dot(run)
    least=Math.min(least,d)
    checked++
    if (d>.6) aligned++
  }
  let ribbon = {}
  if (name==='locks') {
    // Each ring is two consecutive vertices: edge 0 then edge 1, which lies along
    // cross(normal, tangent) at the authored width the shader widens from.
    const centre = new Vector3(...stats.verification.strandContract.headCentreInHeadNode)
    const p0=new Vector3(), p1=new Vector3(), n=new Vector3(), side=new Vector3(), mid=new Vector3()
    let rings=0, widthError=0, across=1, outward=1, unit=0, roots=0
    for (let i=0;i<attr.position.count;i+=2) {
      p0.fromBufferAttribute(attr.position,i); p1.fromBufferAttribute(attr.position,i+1)
      n.fromBufferAttribute(attr.normal,i); tangent.fromBufferAttribute(attr.tangent,i)
      unit=Math.max(unit,Math.abs(n.length()-1),Math.abs(tangent.length()-1))
      assert.ok(attr.uv.getX(i)===0 && attr.uv.getX(i+1)===1,'ribbon edges out of order')
      const t=attr.uv.getY(i), w=2*(.000125+.001075*Math.pow(1-t,1.9))
      side.crossVectors(n,tangent)
      const d=p1.clone().sub(p0)
      across=Math.min(across,d.dot(side)/d.length()/side.length())
      widthError=Math.max(widthError,Math.abs(d.length()/w-1))
      mid.addVectors(p0,p1).multiplyScalar(.5)
      outward=Math.min(outward,mid.sub(centre).normalize().dot(n))
      if (attr.color.getY(i)===0) roots++
      rings++
    }
    assert.ok(across>.98,'UV0.x does not run along cross(normal, tangent): '+across)
    assert.ok(widthError<.012,'ribbon width departs from the shader: '+widthError)
    assert.ok(outward>0 && unit<.02,'strand normals: outward '+outward+', unit '+unit)
    assert.ok(roots>=6500 && roots<=8000,'expected 6,500 to 8,000 fibres, found '+roots)
    ribbon={fibres:roots,rings,minimumAcrossDot:across,maximumWidthError:widthError,minimumOutwardDot:outward,maximumUnitError:unit}
    assert.ok(minG===0 && maxG===1,'locks do not span root to tip')
    assert.ok(ids.size>=45,'expected at least 45 distinct locks, found '+ids.size)
    assert.ok(aligned>checked*.985,'lock tangents depart from the fibre: '+aligned+'/'+checked)
  }
  lockAttributes[name]={vertices:attr.position.count,triangles:index.count/3,distinctLockIds:ids.size,
    minimumOcclusion:minAO,tangentChecks:checked,tangentsAlongFibre:aligned,leastTangentDotFibre:least,...ribbon}
}
const soleClearance = {}
const riders = ['Left','Right'].map(side => {
  const tag = side[0]
  const platform = position(node('Pedal'+side))
  const caster = new Raycaster(platform.clone().addScaledVector(v([0,1,0]),-.02),v([0,1,0]),0,.1)
  const soleMesh = node('Boot'+tag+'Geometry')
  const hits = caster.intersectObject(soleMesh,true)
  assert.ok(hits.length,'missing sole above spindle')
  soleClearance[side]=hits[0].point.y-platform.y-stats.pedalPlatformTopAboveSpindle
  assert.ok(Math.abs(soleClearance[side])<.00025,'sole surface misses pedal top')
  return {
    side, sign: side === 'Left' ? -1 : 1, spec: stats.rig.limbs[side],
    soleMesh, solePoint:soleMesh.worldToLocal(hits[0].point.clone()),
    hip: node('Thigh'+tag), knee: node('Shin'+tag), boot: node('Boot'+tag),
    shoulder: node('UpperArm'+tag), elbow: node('Forearm'+tag), pedal: node('Pedal'+side),
  }
})
const crank = node('CrankGroup'), fork = node('ForkGroup'), rider = node('RiderRoot')
const origin = rider.position.clone()
let maxError = 0, maxLeg = 0, maxArm = 0, maxGripDistance = 0, binds = 0, deformed = 0
function checkError(value, message) {
  assert.ok(value < 3e-6, message+' '+value)
  maxError = Math.max(value, maxError)
}
function solve(start, end, a, b, pole) {
  const dir = end.clone().sub(start), distance = dir.length()
  assert.ok(distance < a+b && distance > Math.abs(a-b), 'target out of reach')
  dir.normalize()
  pole.addScaledVector(dir, -dir.dot(pole)).normalize()
  const along = (a*a-b*b+distance*distance)/(2*distance)
  return start.clone().addScaledVector(dir, along).addScaledVector(pole, Math.sqrt(a*a-along*along))
}
function pointSegment(joint, offset, destination) {
  const target = joint.parent.worldToLocal(destination.clone()).sub(joint.position)
  joint.quaternion.setFromUnitVectors(offset.clone().normalize(), target.normalize())
  joint.updateWorldMatrix(false, true)
}
const angle = degrees => degrees*Math.PI/180
const poseModes = [0, .045]
for (const crouch of poseModes) {
  rider.position.copy(origin).y -= crouch
  rider.rotation.x = -crouch*.6
  for (let step = 0; step <= 72; ++step) {
    const phase = angle(step*5)
    crank.quaternion.setFromAxisAngle(X, phase)
    for (const {spec, sign, hip, knee, boot, pedal, soleMesh, solePoint} of riders) {
      pedal.quaternion.setFromAxisAngle(X, -phase)
      const ankleTarget = position(pedal).add(v(spec.ankleFromSpindle))
      const start = position(hip)
      maxLeg = Math.max(maxLeg, start.distanceTo(ankleTarget))
      const kneeTarget = solve(start, ankleTarget, spec.thigh, spec.shin, v([sign*.06,.05,-1]))
      pointSegment(hip, knee.position, kneeTarget)
      pointSegment(knee, boot.position, ankleTarget)
      checkError(position(boot).distanceTo(ankleTarget), 'ankle')
      const sole = soleMesh.localToWorld(solePoint.clone())
      const platform = position(pedal)
      platform.y += stats.pedalPlatformTopAboveSpindle
      checkError(sole.distanceTo(platform), 'sole to platform')
    }
    for (let steer=-20; steer<=20; ++steer) {
      fork.quaternion.setFromAxisAngle(axis,angle(steer))
      for (const {spec, sign, shoulder, elbow} of riders) {
        const grip = fork.localToWorld(v(spec.gripInFork))
        const start = position(shoulder)
        // The visible hand and wrist are part of the forearm. Solve to the
        // center of its grasp to maintain bar contact through steering.
        const wristTarget = fork.localToWorld(v(spec.gripInFork).add(
          v(spec.wristInForearm).sub(v(spec.gripInForearm))))
        maxArm = Math.max(maxArm,start.distanceTo(wristTarget))
        solve(start,wristTarget,spec.upperArm,spec.forearmToWrist,v([sign*.54,-.82,.56]))
        maxGripDistance = Math.max(maxGripDistance,start.distanceTo(grip))
        const elbowTarget = solve(start, grip, spec.upperArm, spec.forearmToGrip, v([sign*.54,-.82,.56]))
        pointSegment(shoulder, elbow.position, elbowTarget)
        pointSegment(elbow, v(spec.gripInForearm), grip)
        checkError(elbow.localToWorld(v(spec.gripInForearm)).distanceTo(grip), 'grip')
      }
      if (step%12===0 && steer%20===0) {
        scene.updateMatrixWorld(true)
        for (const mesh of skin) {
          mesh.skeleton.update()
          const attr = mesh.geometry.attributes.position
          for (let i=0; i<attr.count; i+=19) {
            const p = mesh.getVertexPosition(i,new Vector3())
            assert.ok(Number.isFinite(p.lengthSq()), 'non-finite skinned vertex')
            if (p.distanceTo(new Vector3().fromBufferAttribute(attr,i))>.001) deformed++
            binds++
          }
        }
      }
    }
  }
}
assert.ok(deformed>binds*.12, 'rider mesh did not follow animated joints')
console.log(JSON.stringify({engine:'Three.js GLTFLoader and SkinnedMesh',crankSamplesPerLeg:73,
  steeringDegrees:[-20,20],steeringSamplesPerArm:41,crouchDepthsMetres:poseModes,
  combinedPoses:73*41*poseModes.length, maximumHipToAnkle:maxLeg,
  maximumShoulderToWrist:maxArm, maximumShoulderToGrip:maxGripDistance,
  maximumContactErrorMetres:maxError, evaluatedSkinVertices:binds,
  measuredSoleClearanceMetres:soleClearance, lockAttributes, gamePose}))
