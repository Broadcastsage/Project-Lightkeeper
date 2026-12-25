"""Makes loader/fsr3/fsr3_spv.h from AMD's FSR 3.1 passes (loader/fsr3/amd, unchanged, MIT). Only needed after a change of them.
Run: python -I loader/shaders/build_fsr3.py    Needs glslc, spirv-val, spirv-cross and spirv-opt (Vulkan SDK)."""
import json, os, shutil, struct, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AMD, TMP = os.path.join(ROOT, 'loader', 'fsr3', 'amd'), os.path.join(ROOT, 'build', 'shaders')
SDK = os.path.join(os.environ.get('VULKAN_SDK', ''), 'Bin')
def tool(name):
    return shutil.which(name) or shutil.which(name, path=SDK) or sys.exit(name + ' not found (Vulkan SDK)')
def run(name, *args):
    r = subprocess.run([tool(name), *args], capture_output=True, text=True)
    if r.returncode: sys.exit(name + ': ' + r.stderr + r.stdout)
    return r.stdout
# What the engine gives: depth with near = 1, vectors at the size of the world and without jitter, colour after tone mapping (hdr 0).
FIXED = dict(UPSAMPLE_SAMPLERS_USE_DATA_HALF=0, ACCUMULATE_SAMPLERS_USE_DATA_HALF=0, REPROJECT_SAMPLERS_USE_DATA_HALF=1,
             POSTPROCESSLOCKSTATUS_SAMPLERS_USE_DATA_HALF=0, UPSAMPLE_USE_LANCZOS_TYPE=2, REPROJECT_USE_LANCZOS_TYPE=1,
             LOW_RESOLUTION_MOTION_VECTORS=1, JITTERED_MOTION_VECTORS=0, INVERTED_DEPTH=1, HDR_COLOR_INPUT=0)
# name here, AMD's file, sharpening, AMD's number of the pass
PASSES = [('prepare_inputs', 'prepare_inputs', 0, 'PREPARE_INPUTS'), ('luma_pyramid', 'luma_pyramid', 0, 'LUMA_PYRAMID'),
          ('shading_change_pyramid', 'shading_change_pyramid', 0, 'SHADING_CHANGE_PYRAMID'), ('shading_change', 'shading_change', 0, 'SHADING_CHANGE'),
          ('prepare_reactivity', 'prepare_reactivity', 0, 'PREPARE_REACTIVITY'), ('luma_instability', 'luma_instability', 0, 'LUMA_INSTABILITY'),
          ('accumulate', 'accumulate', 0, 'ACCUMULATE'), ('accumulate_sharpen', 'accumulate', 1, 'ACCUMULATE_SHARPEN'), ('rcas', 'rcas', 0, 'RCAS')]
CONSTANTS = {'cbFSR3UPSCALER_t': 'cbFSR3Upscaler', 'cbSPD_t': 'cbSPD', 'cbRCAS_t': 'cbRCAS'}  # names in ffx_fsr3upscaler.cpp
os.makedirs(TMP, exist_ok=True)
out = ["// Made by loader/shaders/build_fsr3.py from AMD's FSR 3.1.4 passes (MIT, see NOTICE.md). Do not edit.\n"]
table = []
for name, file, sharp, number in PASSES:
    full, small = (os.path.join(TMP, 'fsr3_' + name + s) for s in ('.spv', '_s.spv'))
    defs = ['-DFFX_GPU=1', '-DFFX_GLSL=1', '-DFFX_FSR3UPSCALER_OPTION_APPLY_SHARPENING=%d' % sharp]
    defs += ['-DFFX_FSR3UPSCALER_OPTION_%s=%d' % o for o in FIXED.items()]
    if name == 'luma_instability': defs.append('-Drgba8=rgba16f')  # AMD's GLSL names another format than the one its code makes this texture with
    gpu = os.path.join(AMD, 'FidelityFX', 'gpu')
    run('glslc', '-fshader-stage=compute', '--target-env=vulkan1.1', '-O', '-g', '-I', gpu, '-I', os.path.join(gpu, 'fsr3upscaler'), *defs,
        os.path.join(AMD, 'passes', 'ffx_fsr3upscaler_%s_pass.glsl' % file), '-o', full)
    j = json.loads(run('spirv-cross', full, '--reflect'))
    names = [(k, CONSTANTS.get(x['name'], x['name']), x['binding']) for k, group in enumerate(('separate_images', 'images', 'ubos')) for x in sorted(j.get(group, []), key=lambda x: x['binding'])]
    if j.get('ssbos') or j.get('textures'): sys.exit(name + ': a kind of resource that fsr3_vk.cpp does not know')
    run('spirv-opt', '--strip-debug', full, '-o', small)
    run('spirv-val', '--target-env', 'vulkan1.1', small)
    data = open(small, 'rb').read()
    words = struct.unpack('<%dI' % (len(data) // 4), data)
    out.append('static const uint32_t fsr3_%s[] = {\n' % name)
    out += ['    ' + ' '.join('0x%08x,' % w for w in words[i:i + 12]) + '\n' for i in range(0, len(words), 12)]
    out.append('};\n')
    table.append('    { FFX_FSR3UPSCALER_PASS_%s, fsr3_%s, sizeof fsr3_%s, {\n%s    } },\n' % (number, name, name, ''.join('        { %d, L"%s", %d },\n' % n for n in names)))
out.append('struct fsr3_binding { int kind; const wchar_t *name; uint32_t slot; };  // kind: 0 texture read, 1 texture written, 2 constants\n')
out.append('static const struct fsr3_shader { uint32_t pass; const uint32_t *code; size_t size; fsr3_binding bindings[16]; } fsr3_shaders[] = {\n' + ''.join(table) + '};\n')
open(os.path.join(ROOT, 'loader', 'fsr3', 'fsr3_spv.h'), 'w', newline='\n').write(''.join(out))
