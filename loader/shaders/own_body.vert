// The player's own body (loader/src/own_body.c), moved by the game's bones of the character.
#version 450
layout(location=0) in vec3 at;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 uv;
layout(location=3) in uvec4 bone;
layout(location=4) in vec4 weight;
layout(location=5) in uint picture;
layout(location=0) out vec2 o_uv;
layout(location=1) out vec3 o_normal;
layout(location=2) out vec3 o_eye;      // from here to the eye
layout(location=3) flat out uint o_picture;
layout(location=4) flat out int o_first;
layout(set=0, binding=0, std430) readonly buffer Actors { vec4 rows[]; };  // of each: 4 of the camera, 3 of the world, the eye, 3 of each bone, 18 of the material
layout(location=5) out vec4 o_whole;    // of the crystal: where in a face, and which face
layout(location=6) out vec4 o_piece;    // where in a piece of it, and the time
layout(location=7) flat out vec4 o_lamp;  // from the crystal to the eye, and how bright it is

// ---- the character screen: his feathers and the crystal in his hand ----
// From the CN Character Lab by criersjs7030-ux (AGPL-3.0, NOTICE.md): profiles/h113/presentation, feather.glsl and crystal.vert.glsl. The rows from
// 252 on are those of own_body.c (lamp): where the crystal is and how much of it is there, and whether it comes apart.
vec3 to_world(int a, vec3 p) { vec4 v = vec4(p, 1); return vec3(dot(rows[a + 4], v), dot(rows[a + 5], v), dot(rows[a + 6], v)); }
vec4 to_screen(int a, vec3 p) { vec4 w = vec4(p, 1); return vec4(dot(rows[a], w), -dot(rows[a + 1], w), dot(rows[a + 2], w), dot(rows[a + 3], w)); }
float chance(float x) {
    vec3 p = fract(x * vec3(.1031, .11369, .13787));
    p += dot(p, p.yzx + 19.19);
    return fract((p.x + p.y) * p.z);
}
vec3 lattice(int r, int col, int f) {  // a corner of the pieces of a face; those on its edges stay, so that no light comes through
    vec3 p = vec3(6 - r, r - col, col);
    if (min(p.x, min(p.y, p.z)) > 0.) {
        float k = float(f * 49 + r * 7 + col);
        vec2 shift = .43 * (vec2(chance(k), chance(k + 242.)) - .5);
        p += vec3(shift, -shift.x - shift.y);
    }
    return p / 6.;
}
vec3 tumble(vec3 p, vec3 axis, float angle) { return p * cos(angle) + cross(axis, p) * sin(angle) + axis * dot(axis, p) * (1. - cos(angle)); }
void crystal(int a, vec4 lamp, float t) {
    int id = int(uv.x);
    bool apart = rows[a + 253].x > .5;
    o_uv = vec2(-1, 0); o_whole = vec4(0); o_piece = vec4(0); o_normal = vec3(0, 0, 1); o_eye = vec3(0);
    gl_Position = vec4(0, 0, -1, 1);  // not there
    if (lamp.w <= .001 || (!apart && id >= 72)) return;
    float phase = t - 5.65, face;
    const vec3 tip[4] = vec3[4](vec3(0, .112, 0), vec3(-.092, -.052, .0531), vec3(.092, -.052, .0531), vec3(0, -.052, -.1062));
    const ivec3 side[4] = ivec3[4](ivec3(0, 1, 2), ivec3(0, 2, 3), ivec3(0, 3, 1), ivec3(3, 2, 1));
    int corner = id % 3;
    vec3 local, n, bary = vec3(corner == 0, corner == 1, corner == 2), whole = bary;
    if (id >= 60) {
        int piece = (id - 60) / 3, k = piece % 144, f = apart ? k / 36 : k % 4;
        ivec3 j = side[f];
        float tilt = .056 * sin(phase * 2.1), r = .30 + phase * .31;
        mat3 spin = mat3(cos(r), 0, -sin(r), 0, 1, 0, sin(r), 0, cos(r)) * mat3(1, 0, 0, 0, cos(tilt), sin(tilt), 0, -sin(tilt), cos(tilt));
        local = spin * tip[j[corner]] * lamp.w;
        n = spin * normalize(cross(tip[j.y] - tip[j.x], tip[j.z] - tip[j.x]));
        face = float(f);
        if (apart) {
            int cell = k % 36, row = int(floor(sqrt(float(cell)) + .0001)), j0 = cell - row * row, i = j0 / 2;
            vec3 A = lattice(row, i, f), B = lattice(row + 1, i + (j0 % 2), f), C = lattice(row + 1 - (j0 % 2), i + 1, f), centre = (A + B + C) / 3.;
            whole = mat3(A, B, C) * bary;
            mat3 surface = spin * mat3(tip[j.x], tip[j.y], tip[j.z]);
            vec3 mid = surface * centre;
            float key = float(k + 3), h = chance(key), g = chance(key + 163.), d = chance(key + 357.);
            float edge = max(centre.x, max(centre.y, centre.z));  // the corners go first
            float age = (t - 6.91 - .64 * (.95 - edge) - .145 * h) / (.53 + .26 * g), u = max(0., age);
            vec3 away = normalize(mid + .031 * vec3(g - .5, h - .5, d - .5));
            vec3 drift = vec3(away.x, .3 * away.y, away.z) * (.044 + .096 * d) * u * (.67 + .33 * u) + vec3(.014 * u * u, (.057 + .136 * g) * u * u, 0);
            vec3 axis = normalize(vec3(g - .47, h - .61, d - .38));
            float angle = (d > .5 ? 1. : -1.) * (1.9 + h * 4.) * u;
            local = mid + drift + tumble(surface * (whole - centre), axis, angle);
            n = tumble(n, axis, angle);
            o_uv = vec2(age, h);
            if (piece >= 144) {  // its dust
                float life = (age - .16) / 1.04, w = (.0014 + .0022 * g) * sin(3.1415926 * clamp(life, 0., 1.));
                local = mid + drift * .85 + axis * (.042 * u) + vec3((bary.y - bary.z) * w, (bary.x - .45) * w * 3.5, 0);
                face = 7. + d;
                o_uv.x = life;
            }
        }
    } else {  // sparks that rise around it
        float s = float(id / 3), life = fract(s * .618034 + t * (.45 + .286 * fract(s * .724)));
        float r = s * 2.39996 + life * .72 + phase * .14, spread = .051 + .079 * fract(1.27 * s + .34) + .028 * life;
        float flicker = sin(3.1415926 * life) * (.65 + .35 * sin(11. * t + 1.13 * s));
        float w = (.0014 + .0029 * fract(s * .339 + .179)) * flicker * (1. - smoothstep(7.1, 7.86, t));
        local = (vec3(spread * cos(r), -.094 + life * (.17 + .105 * fract(s * .377)), spread * sin(r)) + vec3((bary.y - bary.z) * w, (bary.x - .45) * w * 3.2, 0)) * lamp.w;
        n = vec3(0, 0, 1);
        face = 5. + flicker;
    }
    vec3 world = to_world(a, lamp.xyz + local);
    gl_Position = to_screen(a, world);
    o_normal = normalize(to_world(a, n) - to_world(a, vec3(0)));
    o_eye = rows[a + 7].xyz - world;
    o_whole = vec4(whole, face);
    o_piece = vec4(bary, t);
}
void feathers(inout vec3 p, inout vec3 n, float t) {  // those of the collar: their roots stay, their tips wave
    vec3 d = p - vec3(0, 1.55, .005);
    float radius = length(d * vec3(1, .65, 1)), span = radius - .204;
    if (span <= 0.) return;
    vec3 u = normalize(d), tangent = normalize(vec3(-u.z, 0, u.x)), lift = cross(tangent, u);
    float m = min(span * 8., 1.), gate = m * m * (3. - 2. * m), soft = 1. / (1. + 1.65 * span), reach = span * soft * gate;
    vec3 lag = vec3(4, 4.65, 6.1);  // whole waves in the twelve seconds
    vec3 phase = vec3(3, 5, 8) * t * .523598775598299 - lag * span + vec3(dot(u, vec3(1.82, -.43, -1.2)), dot(u, vec3(-2.4, 1.75, 2.2)), dot(u, vec3(4.2, 3.1, -3.8)));
    vec3 s = sin(phase), c = cos(phase), heave = vec3(.113, .043, .018);
    vec2 drift = vec2(.029, .020);
    float f = min(span * 12., 1.), extra = .04 + .115 * smoothstep(-.75, -.38, u.z);
    extra *= smoothstep(.18, .60, abs(u.x)) * (1. - .5 * smoothstep(.30, .57, u.z));
    float gain = 1. + extra * f * f * (3. - 2. * f);
    vec3 wave = lift * dot(heave, s) + tangent * dot(drift, c.xy), bend = .024 * lift + gain * wave;
    p += reach * bend;
    float slope = soft * (gate * soft + span * 48. * m * (1. - m));
    vec3 db = tangent * dot(drift, s.xy * lag.xy) - lift * dot(heave, c * lag);
    vec3 delta = bend * slope + reach * (gain * db + extra * 72. * f * (1. - f) * wave), grad = d * vec3(1, .4225, 1) / radius;
    n -= grad * (dot(n, delta) / (1. + dot(grad, delta)));
}

void main() {
    int a = gl_InstanceIndex * 256;
    float time = rows[a + 7].w - 1.;  // of the character screen; less than nothing elsewhere
    vec4 lamp = time >= 0. ? rows[a + 252] : vec4(0);
    o_picture = picture;
    o_first = a;
    o_lamp = vec4(rows[a + 7].xyz - to_world(a, lamp.xyz), lamp.w * (1. - smoothstep(7.05, 8.21, time)));
    if ((picture & 2048u) != 0u) { crystal(a, lamp, time); return; }
    o_whole = o_piece = vec4(0);
    vec4 x = vec4(0), y = x, z = x;
    float collar = 0.;
    for (int i = 0; i < 4; i++) {
        int b = a + 8 + int(bone[i]) * 3;
        x += rows[b] * weight[i]; y += rows[b + 1] * weight[i]; z += rows[b + 2] * weight[i];
        if (bone[i] == 42u || bone[i] == 59u || bone[i] == 63u) collar += weight[i];
    }
    vec3 moved = at, turned = normal;
    if (time >= 0. && (picture & 512u) != 0u && collar > .5) feathers(moved, turned, time);
    vec4 p = vec4(moved, 1);
    vec3 w = to_world(a, vec3(dot(x, p), dot(y, p), dot(z, p)));
    gl_Position = to_screen(a, w);
    vec3 n = vec3(dot(x.xyz, turned), dot(y.xyz, turned), dot(z.xyz, turned));
    o_normal = vec3(dot(rows[a + 4].xyz, n), dot(rows[a + 5].xyz, n), dot(rows[a + 6].xyz, n));
    o_eye = rows[a + 7].xyz - w;
    o_uv = uv;
}
