// The TSL harness supplies review camera constants and three Capture records.
// All positions here are glTF object metres relative to the bounding-sphere center.
struct Capture {
    right: vec3f, up: vec3f, outward: vec3f, offset: vec2f,
    width: f32, tile: vec2i, weight: f32,
}

/* REVIEW_CONSTANTS */

fn projectCell(p: vec3f, v: Capture) -> vec2f {
    let xy = (vec2f(dot(p, v.right), dot(p, v.up)) - v.offset) / v.width;
    return vec2f(0.5 + xy.x, 0.5 - xy.y);
}

fn inCell(uv: vec2f) -> bool {
    return all(uv >= vec2f(0)) && all(uv < vec2f(1));
}

fn pixelAt(uv: vec2f, v: Capture) -> vec2i {
    return v.tile * CELL + clamp(vec2i(floor(uv * f32(CELL))), vec2i(0), vec2i(CELL-1));
}

fn filterUV(uv: vec2f, v: Capture) -> vec2f {
    let local = clamp(uv * f32(CELL), vec2f(0.5), vec2f(f32(CELL) - 0.5));
    return (vec2f(v.tile * CELL) + local) / f32(4 * CELL);
}

// Positive in free space in front of the baked surface. Fetch the nearest
// depth: interpolating samples across the arch/sky boundary would invent a wall.
fn residual(g: texture_2d<f32>, p: vec3f, v: Capture) -> f32 {
    let d = textureLoad(g, pixelAt(projectCell(p, v), v), 0).a;
    return (2.0*d - 1.0)*RADIUS + dot(p, v.outward);
}

fn traceView(c: texture_2d<f32>, g: texture_2d<f32>, eye: vec3f, ray: vec3f,
             near: f32, far: f32, v: Capture) -> f32 {
    let step = (far - near) / 128.0;
    var previous = near;
    var wasFree = true;
    for (var i = 0; i <= 128; i++) {
        let t = near + f32(i)*step;
        let p = eye + ray*t;
        let uv = projectCell(p, v);
        let err = residual(g, p, v);
        let covered = inCell(uv) && textureLoad(c, pixelAt(uv, v), 0).a > 0.04;
        if (wasFree && covered && err <= 0.0) {
            var lo = previous;
            var hi = t;
            for (var k = 0; k < 7; k++) {
                let m = 0.5*(lo + hi);
                let q = eye + ray*m;
                let u = projectCell(q, v);
                if (inCell(u) && textureLoad(c, pixelAt(u, v), 0).a > 0.04 && residual(g, q, v) <= 0.0) {
                    hi = m;
                } else {
                    lo = m;
                }
            }
            // Reject sign flips across unrelated depths and through empty pixels.
            if (abs(residual(g, eye + ray*hi, v)) < tolerance(v)) { return hi; }
        }
        previous = t;
        wasFree = !covered || err > 0.0;
    }
    return MISS;
}

fn tolerance(v: Capture) -> f32 { return 2.5*v.width/f32(CELL); }

fn compareImpostor(c: texture_2d<f32>, g: texture_2d<f32>, s: sampler,
                   pixel: vec2f, corrected: bool) -> vec4f {
    let screen = pixel / OUTPUT_SIZE - 0.5;
    let plane = (screen.x*VIEW_RIGHT - screen.y*VIEW_UP)*PLANE_WIDTH;
    let eye = VIEW_OUT*DISTANCE;
    let ray = normalize(plane-eye);
    var p = plane;
    if (corrected) {
        let middle = -dot(eye, ray);
        let perpendicular = eye + middle*ray;
        let chord2 = RADIUS*RADIUS - dot(perpendicular, perpendicular);
        if (chord2 <= 0.0) { return vec4f(0); }
        let halfChord = sqrt(chord2);
        var hit = MISS;
        for (var j=0; j<3; j++) {
            hit = min(hit, traceView(c, g, eye, ray, middle-halfChord, middle+halfChord, VIEWS[j]));
        }
        if (hit == MISS) { return vec4f(0); }
        p = eye + ray*hit;
    }
    // Project precisely one point into all three maps. Samples at an incompatible
    // depth are occluded in that source view; renormalize the surviving weights.
    var premul = vec4f(0);
    var total = 0.0;
    for (var j=0; j<3; j++) {
        let v = VIEWS[j];
        let uv = projectCell(p, v);
        if (!inCell(uv)) { continue; }
        let pos = filterUV(uv, v);
        let color = textureSampleLevel(c, s, pos, 0.0);
        if (corrected && (color.a < 0.04 || abs(residual(g, p, v)) >= tolerance(v))) { continue; }
        let n = normalize(textureSampleLevel(g, s, pos, 0.0).rgb * 2.0 - 1.0);
        let lit = color.rgb * (AMBIENT + KEY * max(dot(n, SUN), 0.0));
        premul += v.weight * vec4f(lit*color.a, color.a);
        total += v.weight;
    }
    return select(premul, premul/max(total, 0.00001), corrected);
}
