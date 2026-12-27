// The player's own body (loader/src/own_body.c). It writes what the game's own shader of a character writes, and the game lights it with
// everything else: light from around with the distance, material, colour, normal, distance. docs/osiris.md has how each one is made.
#version 450
layout(location=0) in vec2 uv;
layout(location=1) in vec3 i_normal;
layout(location=2) in vec3 i_eye;
layout(location=3) flat in uint picture;  // the number; +256: it glows; +512: it is cut out by its alpha
layout(location=4) flat in int first;     // of this actor's rows
layout(location=0) out vec4 around;
layout(location=1) out vec4 material;
layout(location=2) out vec4 colour;
layout(location=3) out vec4 o_normal;
layout(location=4) out vec4 distance_;
layout(location=5) in vec3 bind_at;
layout(set=0, binding=0, std430) readonly buffer Actors { vec4 rows[]; };
layout(set=0, binding=1, std430) readonly buffer Pictures { uint texel[]; };
const int SIDE = 1024, LEVELS = 11, WHOLE = 1398101;  // the texels of all levels of one
const int LIGHT = 212;  // the constants of the game's own material: ambient, camera, eye, exposure, two lights from the eye, ...
vec4 smooth_(int start, int side, vec2 u) {
    vec2 c = fract(u) * float(side) - .5, f = fract(c);
    ivec2 a = ivec2(floor(c)) & (side - 1), b = (a + 1) & (side - 1);
    vec4 p = unpackUnorm4x8(texel[start + a.y * side + a.x]), q = unpackUnorm4x8(texel[start + a.y * side + b.x]);
    vec4 r = unpackUnorm4x8(texel[start + b.y * side + a.x]), s = unpackUnorm4x8(texel[start + b.y * side + b.x]);
    return mix(mix(p, q, f.x), mix(r, s, f.x), f.y);
}
int level_start(int l) { int at = 0; for (int i = 0; i < l; i++) at += (SIDE >> i) * (SIDE >> i); return at; }
vec4 look(int which, float level) {
    int l = int(level), m = min(l + 1, LEVELS - 1);
    return mix(smooth_(which * WHOLE + level_start(l), SIDE >> l, uv), smooth_(which * WHOLE + level_start(m), SIDE >> m, uv), fract(level));
}
void main() {
    vec2 du = dFdx(uv), dv = dFdy(uv);
    vec3 dx = dFdx(-i_eye), dy = dFdy(-i_eye);
    float level = clamp(.5 * log2(max(max(dot(du, du), dot(dv, dv)) * float(SIDE * SIDE), 1e-9)) - .5, 0., float(LEVELS - 1));
    int n = int(picture & 255u) * 2;
    vec4 c = look(n, level), d = look(n + 1, level);
    if ((picture & 512u) != 0u && c.a < .4) discard;
    vec3 V = normalize(i_eye), N = normalize(i_normal);
    if (dot(N, V) < -.2) N = -N;  // the back of a feather or of cloth
    vec3 a = cross(dy, N), b = cross(N, dx), T = a * du.x + b * dv.x, B = -(a * du.y + b * dv.y);
    float len = max(dot(T, T), dot(B, B));
    vec2 bump = d.xy * 2. - 1.;
    if (len > 1e-20) N = normalize(N + (T * bump.x + B * bump.y) * inversesqrt(len));
    vec3 base = c.rgb * c.rgb;
    float rough = clamp(d.z, .1, 1.), metal = d.w;
    // A plain light of ours: the colour of the place, more from above than from below, and a soft lamp at the eye. The sun and the shadows are the game's
    bool known = rows[first + LIGHT + 7].z == 1.;  // the place has a colour of its own
    vec3 place = known ? max(rows[first + LIGHT + 9].rgb, vec3(0.)) * rows[first + LIGHT].w : vec3(0.);
    float visible = known ? rows[first + LIGHT + 9].w : 0.;
    float above = .7 + .3 * N.y, lamp = max(dot(N, V), 0.);
    vec3 lit = rows[first + LIGHT].rgb + (place + rows[first + LIGHT + 4].x * .5) * above + base * lamp * rows[first + LIGHT + 5].x;
    if ((picture & 256u) != 0u) lit += base * 6.;
    if ((picture & 1024u) != 0u) {
        vec3 emission = look(n + 2, level).rgb;
        lit += emission * emission * 4.;
    }
    float time = rows[first + 7].w - 1.;
    if (time >= 0.) {
        float pulse = smoothstep(3.8, 5., time) * (1. - smoothstep(7.7, 9.1, time));
        vec3 blue = vec3(.095, .44, 1.);
        float edge = pow(1. - abs(dot(N, V)), 2.);
        vec3 world = rows[first + 7].xyz - i_eye;
        vec3 to_crystal = vec3(-.274, 1.67, -.35) - world;
        float reach = pulse / (1. + 12. * dot(to_crystal, to_crystal));
        float facing = .25 + .75 * max(0., dot(N, normalize(to_crystal)));
        lit += blue * (.30 * edge + 2.2 * reach * facing);
        base += blue * (.025 * edge + .48 * reach * facing);
        float cuff = smoothstep(.26,.33,abs(bind_at.x)) * smoothstep(1.08,1.14,bind_at.y) *
                     (1.-smoothstep(1.25,1.35,bind_at.y));
        if ((picture & 3072u) == 0u) {
            float band = cuff * (.14 + .80 * pulse) * (edge + .40);
            lit += blue * band;
            base += blue * band * .25;
        }
        if ((picture & 2048u) != 0u) {
            if (pulse < .03) discard;
            float facet = .55 + .45 * abs(N.z);
            lit = mix(blue * 4., vec3(.75,.94,1.) * 5., facet) * pulse;
            base = blue * facet;
            rough = .2;
            metal = 0.;
        }
    }
    float away = rows[first + LIGHT + 1].z / gl_FragCoord.w;
    around = vec4(clamp(lit, vec3(0.), vec3(1000.)), away);
    material = vec4(metal, rough, 1., max(visible, 0.));
    colour = vec4(base, 1. / 255.);
    o_normal = vec4(N * (127. / 255.) + 127. / 255., 0.);
    distance_ = vec4(away);
}
