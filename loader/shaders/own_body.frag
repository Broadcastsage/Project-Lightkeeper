// The player's own body (loader/src/own_body.c). It writes what the game's own shader of a character writes, and the game lights it with
// everything else: light from around with the distance, material, colour, normal, distance. docs/osiris.md has how each one is made.
#version 450
layout(location=0) in vec2 uv;
layout(location=1) in vec3 i_normal;
layout(location=2) in vec3 i_eye;
layout(location=3) flat in uint picture;  // the number; +256: it glows; +512: it is cut out by its alpha; +4096: light over the rest; +8192: the glass; +16384: its glow; +65536: his sword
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
const float BRIGHT = 3.;  // of the bracers, by eye
const int LIGHT = 212;  // the constants of the game's own material: ambient, camera, eye, exposure, two lights from the eye, ...
vec4 smooth_(int start, int side, vec2 u) {
    vec2 c = fract(u) * float(side) - .5, f = fract(c);
    ivec2 a = ivec2(floor(c)) & (side - 1), b = (a + 1) & (side - 1);
    vec4 p = unpackUnorm4x8(texel[start + a.y * side + a.x]), q = unpackUnorm4x8(texel[start + a.y * side + b.x]);
    vec4 r = unpackUnorm4x8(texel[start + b.y * side + a.x]), s = unpackUnorm4x8(texel[start + b.y * side + b.x]);
    return mix(mix(p, q, f.x), mix(r, s, f.x), f.y);
}
int level_start(int l) { int at = 0; for (int i = 0; i < l; i++) at += (SIDE >> i) * (SIDE >> i); return at; }
vec4 look(int which, float level, vec2 uv) {
    int l = int(level), m = min(l + 1, LEVELS - 1);
    return mix(smooth_(which * WHOLE + level_start(l), SIDE >> l, uv), smooth_(which * WHOLE + level_start(m), SIDE >> m, uv), fract(level));
}
vec4 look(int which, float level) { return look(which, level, uv); }
float level_of(vec2 u) {
    vec2 du = dFdx(u), dv = dFdy(u);
    return clamp(.5 * log2(max(max(dot(du, du), dot(dv, dv)) * float(SIDE * SIDE), 1e-9)) - .5, 0., float(LEVELS - 1));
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
// The light on the character screen, that of Character Lab's profiles/h113/render/model.frag: a cold lamp from the right, a warm one from
// the left, violet from above, and for black cloth and feathers a sheen of their own. c: the picture's colour; edge: of a feather's card
const vec3 AROUND = vec3(-1, 1, -1);  // the Lab's camera is on the other side
vec3 studio(vec3 c, vec3 N, vec3 V, bool feather, bool coat, bool hair, bool skin, float edge) {
    vec3 forward = normalize(vec3(V.x, 0., V.z)), R = vec3(forward.z, 0., -forward.x);
    vec3 L = normalize(forward * .52 + R * .86 + vec3(0., .87, 0.)), B = normalize(-forward * .36 - R * .75 + vec3(0., .47, 0.));
    vec3 base = pow(c, vec3(2.12));
    float sun = max(dot(N, L), 0.), nv = clamp(dot(N, V), 0., 1.), rim = pow(1. - nv, 3.);
    float gold = smoothstep(.045, .22, base.r - base.b) * smoothstep(.085, .40, base.g);
    float half_ = max(dot(N, normalize(L + V)), 0.);
    vec3 shine = mix(vec3(.029) * pow(half_, 20.), vec3(1.55, 1.43, 1.02) * pow(half_, 38.), gold);
    shine += vec3(.64, .58, .37) * gold * pow(rim, 1.6) * (.28 + .72 * sun);
    shine += (.26 + base) * vec3(.19, .25, .335) * max(dot(B, N), 0.) * (.42 + rim * 1.78);
    vec3 light = base * (vec3(.305, .335, .395) + sun * vec3(.87, .84, .77)) * mix(1., .295, gold) + shine + vec3(.026, .029, .036) * rim;
    float grey = dot(c, vec3(.22, .66, .12));
    float cloth = feather ? 1. : .78 * (1. - smoothstep(.018, .076, c.r - c.b)) * (1. - smoothstep(.34, .52, grey));
    if (hair || skin) cloth = 0.;  // the grey of his beard is not cloth
    vec3 refl = reflect(-V, N);
    float top = pow(half_, feather ? 49. : 70.);
    float side = pow(max(0., dot(normalize(vec3(refl.x, .38 * refl.y, refl.z)), normalize(-R + .06 * forward))), 19.);
    float fringe = pow(max(0., dot(N, B)), 3.) * (.07 + 1.6 * rim);
    vec3 glint = mix(vec3(.49, .64, .89), vec3(.79, .89, 1.), nv) * (top * .265 + side * (feather ? .097 : .075) + fringe * .31 + .041 * rim);
    if (feather) {
        float crown = pow(max(0., dot(N, normalize(-.22 * forward + .34 * R + vec3(0., 1., 0.)))), 3.);
        glint += vec3(.49, .71, 1.) * (.052 * crown + .064 * pow(1. - nv, 2.) * max(0., .35 + .65 * N.y) + .022 * edge);
    }
    vec3 raven = vec3(.64, .79, 1.) * pow(grey, 2.5) * (.087 + .155 * sun) + glint * (.34 + 1.08 * smoothstep(.075, .42, grey));
    light = mix(light, raven, cloth);
    // Where on him this is, from the middle of him: idle_camera() has the eye at -.22, 1.5, -8.3
    float x = .1048 + i_eye.x, y = 1.5 - i_eye.y;
    float right = smoothstep(-.28, .31, x), upper = smoothstep(.55, 1.42, y), head = smoothstep(1.43, 1.68, y);
    vec3 K = normalize(vec3(.91, .84, .48)), F = normalize(vec3(-1., .48, -.26)), U = normalize(vec3(-.10, .82, .64));
    float key = pow(max(0., .16 + .84 * dot(N, K)), 1.45) * (.37 + .87 * right), kick = pow(max(0., .12 + .88 * dot(N, F)), 1.45) * (1. - right);
    float fill = max(0., dot(N, U)), fres = pow(1. - nv, 2.45), ks = max(dot(N, normalize(V + K)), 0.), fs = max(dot(N, normalize(V + F)), 0.);
    const vec3 cold = vec3(.805, 1.04, .995), warm = vec3(.98, .39, .35), sky = vec3(.47, .52, 1.15);
    vec3 portrait = base * (vec3(.45, .42, .63) + sky * (.43 + .83 * fill) + cold * key * 2.1 + warm * kick * 2.4) * mix(.76, .50, gold);
    vec3 spark = cold * pow(ks, 35.) * (.42 + right) + warm * pow(fs, 26.) * (1. - right);
    portrait += gold * (cold * key * .52 + warm * kick * .64 + vec3(1., .9, .6) * fres * .65) + (.16 + .42 * upper) * fres * (cold * key + warm * kick + sky * .08);
    portrait = portrait * mix(vec3(.79, .85, .94), vec3(.36, .46, .383) * (.73 + .56 * right), gold) + spark * mix(.086, 1.78, gold);
    float fiber = smoothstep(.06, .39, grey);
    vec3 fabric = light * .68 + base * (sky * (.39 + .35 * fill) + cold * key * .95 + warm * kick * 1.36);
    fabric += ((.006 + .021 * upper) * sky + (.046 + .125 * upper) * spark) * (.42 + fiber);
    if (feather) {
        vec3 silk = cold * (key * (.20 + .28 * right) + pow(ks, 17.) * .32) + warm * (kick * .41 + pow(fs, 18.) * .23 * (1. - right)) + sky * (.012 + .052 * fill * fill);
        silk += (fres + .44 * edge) * (cold * (.035 + .33 * right) + warm * (.24 * (1. - right)));
        float shoulder = smoothstep(1.34, 1.56, y);
        fabric += silk * (.19 + 1.27 * fiber) * (.87 + .54 * head);
        fabric *= mix(vec3(.79, .87, 1.29), vec3(.90, 1.03, 1.), right * shoulder) * (.253 + .109 * shoulder + .19 * shoulder * (.62 * right + .38 * head));
        fabric += spark * .043 * fiber;
    } else fabric = (fabric + fres * (cold * key + warm * kick) * .25) * vec3(.74, .81, 1.13);
    // Ours, by eye after the Lab's video: its model has a colour on each part, that of the player's body only its pictures
    portrait *= mix(coat ? .8 + 1.4 * smoothstep(.3, .6, grey) : 1.15, 1.9, gold);
    if (skin) portrait = portrait * vec3(1.55, 1.38, 1.22) + base * vec3(.20, .13, .09);
    if (hair) portrait *= vec3(1.25, 1.2, 1.12);
    if (coat) fabric = fabric * vec3(.55, .72, 1.25) + base * vec3(.18, .26, .62) * (.35 + key + .5 * kick);
    return mix(portrait, fabric, cloth);
}
// The bracers: rings and signs of light around them, and glass with something moving in it. The numbers and the speeds are those of
// their own materials (docs/osiris.md), the fire in the glass is ours. This is laid over what is drawn already: alpha is how much of that goes.
void over() {
    int n = int(picture & 255u) * 2;
    float facing = abs(dot(normalize(i_eye), normalize(i_normal))), away = 1. - facing, edge = away * away, clock = rows[first + 254].x;
    float wave = .5 + .5 * sin(6.2831853 * (uv.y - .35 * clock)), breath = .85 + .15 * sin(6.2831853 * .45 * clock);  // whole waves in the 20 s
    vec3 light;
    float cover = 0., some;
    if ((picture & 16384u) != 0u) {  // the glow around the glass: a wider one, gone at its edge
        float f = facing * facing * (3. - 2. * facing);
        light = vec3(1., .20, .012) * f * (.42 + .38 * wave) * breath;
        some = max(.001, .4 * f);
    } else if ((picture & 8192u) != 0u) {
        // Ours: there it is grey glass. Here it is fire behind the facets: two layers of them, one against the other, and a wave that runs through
        float l = level_of(uv);
        vec2 bend = look(n + 1, level_of(uv * vec2(2., 1.)), uv * vec2(2., 1.) - vec2(0., fract(.05 * clock))).xy;
        float x = look(n, l, uv + bend - vec2(0., fract(.1 * clock))).r, y = look(n, min(l + .6, 10.), uv * 1.6 - bend + vec2(fract(.05 * clock), fract(.15 * clock))).r;
        float heat = clamp(2.1 * x * x * (.35 + y) * (.65 + .6 * wave), 0., 1.) * breath;
        light = mix(vec3(.24, .016, .001), vec3(1.25, .27, .016), smoothstep(.06, .5, heat));
        light += vec3(3.6, 1.7, .34) * pow(smoothstep(.36, .95, heat), 2.) + vec3(.9, .2, .012) * edge;
        cover = .92;
        some = cover;
    } else {
        vec3 tint = mix(vec3(.5691, .5578, .5908), vec3(.0764, .4581, .6027), edge), c = look(n, level_of(uv)).rgb;
        c *= c;
        light = c * (c + tint - 2. * c * tint) + c * tint;
        float m = max(light.r, max(light.g, light.b));
        cover = min(1., 1.6 * m);  // or gold and silver in a strong light would make it white
        some = max(sqrt(min(m, 1.)), .001);
    }
    material = o_normal = distance_ = vec4(0.);
    if (rows[first + 7].w > 0.) {  // the character screen: every colour there is .1, and the light has the rest
        around = vec4(light * 2.5 / .1, cover);
        colour = vec4(0.);
        return;
    }
    // Elsewhere the game multiplies the light with the colour, so that both have to give some
    float most = max(light.r, max(light.g, light.b));
    around = vec4(vec3(BRIGHT * most / some), some);
    colour = vec4(light / max(most, .0001) * some * .75, some);
}
void main() {
    if ((picture & 2048u) != 0u) { crystal(); return; }
    if ((picture & 4096u) != 0u) { over(); return; }
    vec2 du = dFdx(uv), dv = dFdy(uv);
    vec3 dx = dFdx(-i_eye), dy = dFdy(-i_eye);
    float level = level_of(uv);
    int n = int(picture & 255u) * 2;
    vec4 c = look(n, level), d = look(n + 1, level);
    if ((picture & 512u) != 0u && c.a < .4) discard;
    vec3 V = normalize(i_eye), N = normalize(i_normal);
    if (dot(N, V) < -.2) N = -N;  // the back of a feather or of cloth
    vec3 a = cross(dy, N), b = cross(N, dx), T = a * du.x + b * dv.x, B = -(a * du.y + b * dv.y);
    float len = max(dot(T, T), dot(B, B));
    vec2 bump = d.xy * 2. - 1.;
    if (len > 1e-20) N = normalize(N + (T * bump.x + B * bump.y) * inversesqrt(len));
    float edge = min(1., fwidth(c.a)), away = rows[first + LIGHT + 1].z / gl_FragCoord.w;
    o_normal = vec4(N * (127. / 255.) + 127. / 255., 0.);
    distance_ = vec4(away);
    if (rows[first + 7].w > 0.) {
        bool feather = (picture & 255u) == 9u, coat = (picture & 255u) == 10u || (picture & 255u) == 1u;  // the coat and the legs; its tails are cut out as well
        vec3 shown = studio(c.rgb, N * AROUND, V * AROUND, feather, coat, (picture & 255u) == 0u, (picture & 255u) == 4u, edge);
        if (lamp_eye.w > 0.) shown += from_crystal(N, V);
        shown *= 3.;
        if ((picture & 1024u) != 0u) { vec3 e = look(n + 2, level).rgb; shown += 1.1 * e * e; }
        // A dark surface in a strong light, so that the lamps of the stage add little. Darker than this only makes him grey: what is left is their reflection
        around = vec4(min(shown / .1, vec3(1000.)), away);
        material = vec4(0., 1., 1., 0.);
        colour = vec4(vec3(.1), 1. / 255.);
        return;
    }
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
        if ((picture & 65536u) == 0u) lit += emission * emission * 4.;
        else {  // the blade of the sword is Solar Light, that of the bracers: a wave runs through it, and it is hotter where one sees it from the side
            float hot = smoothstep(.3, .6, max(emission.r, max(emission.g, emission.b))), side = 1. - abs(dot(N, V)), clock = rows[first + 254].x;
            float wave = .5 + .5 * sin(6.2831853 * (3. * uv.y - .8 * clock)), detail = c.r * c.r;
            vec3 fire = mix(vec3(1., .16, .008), vec3(1., .42, .06), clamp(.55 * wave + .8 * side * side, 0., 1.));
            base = mix(base, fire, hot);
            metal *= 1. - hot;
            lit = mix(lit, vec3(BRIGHT * (.55 + .6 * detail + .35 * wave)), hot);
        }
    }
    around = vec4(clamp(lit, vec3(0.), vec3(1000.)), away);
    material = vec4(metal, rough, 1., max(visible, 0.));
    colour = vec4(base, 1. / 255.);
}
