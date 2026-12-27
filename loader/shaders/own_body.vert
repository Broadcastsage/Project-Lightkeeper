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
void main() {
    int a = gl_InstanceIndex * 256;
    vec4 x = vec4(0), y = x, z = x;
    for (int i = 0; i < 4; i++) {
        int b = a + 8 + int(bone[i]) * 3;
        x += rows[b] * weight[i]; y += rows[b + 1] * weight[i]; z += rows[b + 2] * weight[i];
    }
    vec4 p = vec4(at, 1), o = vec4(dot(x, p), dot(y, p), dot(z, p), 1);
    vec3 n = vec3(dot(x.xyz, normal), dot(y.xyz, normal), dot(z.xyz, normal));
    vec4 w = vec4(dot(rows[a + 4], o), dot(rows[a + 5], o), dot(rows[a + 6], o), 1);
    gl_Position = vec4(dot(rows[a], w), -dot(rows[a + 1], w), dot(rows[a + 2], w), dot(rows[a + 3], w));
    o_normal = vec3(dot(rows[a + 4].xyz, n), dot(rows[a + 5].xyz, n), dot(rows[a + 6].xyz, n));
    o_eye = rows[a + 7].xyz - w.xyz;
    o_uv = uv;
    o_picture = picture;
    o_first = a;
}
