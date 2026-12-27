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
layout(location=5) in vec4 whole;
layout(location=6) in vec4 piece;
layout(location=7) flat in vec4 lamp_eye;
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
// The crystal of the character screen and its light on him: from the CN Character Lab by criersjs7030-ux (AGPL-3.0, NOTICE.md),
// profiles/h113/presentation/crystal.frag.glsl
void crystal() {
    vec3 v = normalize(i_eye), n = normalize(i_normal), rgb;
    if (dot(v, n) < 0.) n = -n;
    float t = piece.w, face = whole.w, s = max(.01, lamp_eye.w);
    if (face > 6.5) {
        if (uv.x <= 0. || uv.x >= 1.) discard;
        rgb = mix(vec3(.16, 1.35, 3.45), vec3(4.4, 6., 7.4), face - 7.) * sin(3.14159265 * uv.x);
    } else if (face > 4.) rgb = mix(vec3(.23, 1.7, 3.6), vec3(3., 5., 7.), face - 5.) * s;
    else {
        vec3 bc = whole.xyz, px = bc / max(fwidth(bc), vec3(.00001));
        float bevel = 1. - smoothstep(.12, 1.42, min(px.x, min(px.y, px.z))), e = min(bc.x, min(bc.y, bc.z));
        float inner = 1. - smoothstep(.002, .018, abs(e - .072)), glint = pow(clamp(1. - abs(dot(n, v)), 0., 1.), 2.);
        float wave = bc.x + .19 * bc.y - .07 * bc.z + .12 * sin(2.06 * t + face);
        float sweep = exp(-120. * abs(wave - .426 + .33 * sin(2.36 * t)));
        rgb = mix(vec3(.11, 1.45, 2.54), vec3(1.31, 2.79, 4.18), smoothstep(0., .83, bc.x)) * (.60 + .59 * max(0., dot(n, normalize(vec3(.63, .44, -.62)))));
        rgb += vec3(1.78, 1.89, 1.78) * exp(-18. * pow(abs(wave - .46), 2.)) * (.68 + e) + vec3(2.2, 2.4, 2.8) * exp(-24. * abs(wave - .58));
        rgb += vec3(.66, 1.7, 2.) * (.45 * inner + glint) + vec3(3.84, 4.7, 4.9) * (bevel + .64 * sweep);
        rgb *= (.88 + .12 * cos(t * 4.9)) * (.48 + .52 * s);
        float age = uv.x;  // of a piece that has come loose
        px = piece.xyz / max(fwidth(piece.xyz), vec3(.0001));
        float crack = 1. - smoothstep(.1, .94, min(px.x, min(px.y, px.z))), flash = smoothstep(-.24, -.04, age) * (1. - smoothstep(0., .28, age)), peel = smoothstep(-.10, .14, age);
        rgb = mix(rgb, vec3(.06, .77, 1.72) * (.50 + uv.y) + vec3(.29, .54, .75) * glint, peel) + crack * (vec3(2.2, 4.2, 5.6) * flash + vec3(.5, 1.4, 2.5) * peel);
        if (age > .17) {
            float gone = smoothstep(.17, 1., age), noise = fract(52.982 * fract(dot(floor(gl_FragCoord.xy), vec2(.06711, .00583))));
            if (gone > .38 * noise + .62 * dot(piece.xyz, vec3(.09, .91, .37))) discard;
            rgb *= 1. - .66 * gone;
        }
    }
    float away = rows[first + LIGHT + 1].z / gl_FragCoord.w;
    rgb *= 1.8;  // this client shows it darker than the Lab's
    float most = max(max(rgb.r, max(rgb.g, rgb.b)), .001);  // the game multiplies the light from around with the colour
    around = vec4(vec3(most), away);
    material = vec4(0., .5, 1., 0.);
    colour = vec4(rgb / most, 1. / 255.);
    o_normal = vec4(n * (127. / 255.) + 127. / 255., 0.);
    distance_ = vec4(away);
}
vec3 from_crystal(vec3 n, vec3 v) {
    vec3 to = i_eye - lamp_eye.xyz;
    float d2 = max(.0001, dot(to, to));
    vec3 l = to * inversesqrt(d2);
    float much = lamp_eye.w * lamp_eye.w * (1. - smoothstep(.075, .37, d2)) / (1. + 65. * d2);
    return much * (vec3(.104, .616, 1.32) * (.15 + 1.69 * max(dot(n, l), 0.)) + vec3(.46, 1.23, 1.89) * pow(max(0., dot(n, normalize(l + v))), 22.));
}
void main() {
    if ((picture & 2048u) != 0u) { crystal(); return; }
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
    if (lamp_eye.w > 0.) {  // added to what he shows, not multiplied with his dark clothes
        vec3 blue = 1.8 * from_crystal(N, V), shown = lit * base + blue;
        base = min(base + .3 * blue, vec3(1.));
        lit = shown / max(base, vec3(.001));
        metal *= 1. - min(1., blue.b);
    }
    float away = rows[first + LIGHT + 1].z / gl_FragCoord.w;
    around = vec4(clamp(lit, vec3(0.), vec3(1000.)), away);
    material = vec4(metal, rough, 1., max(visible, 0.));
    colour = vec4(base, 1. / 255.);
    o_normal = vec4(N * (127. / 255.) + 127. / 255., 0.);
    distance_ = vec4(away);
}
