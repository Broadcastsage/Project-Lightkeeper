# Makes loader/src/own_body_spv.h from own_body.vert and own_body.frag. Only needed after a change of them. Needs glslc and spirv-val (Vulkan SDK).
$ErrorActionPreference = 'Stop'
$tmp = (New-Item -ItemType Directory -Force "$PSScriptRoot/../../build/shaders").FullName
$out = "// Made by loader/shaders/build_own_body.ps1 from own_body.vert and own_body.frag. Do not edit.`n"
foreach ($v in 'vert', 'frag') {
    $spv = Join-Path $tmp "own_body.$v.spv"
    glslc --target-env=vulkan1.1 -O "$PSScriptRoot/own_body.$v" -o $spv
    if ($LASTEXITCODE) { throw 'glslc failed' }
    spirv-val --target-env vulkan1.1 $spv
    if ($LASTEXITCODE) { throw 'spirv-val failed' }
    $b = [IO.File]::ReadAllBytes($spv)
    $w = for ($i = 0; $i -lt $b.Length; $i += 4) { '0x{0:x8},' -f [BitConverter]::ToUInt32($b, $i) }
    $out += "static const uint32_t own_body_$v[] = {`n"
    for ($i = 0; $i -lt $w.Count; $i += 12) { $out += '    ' + ($w[$i..([Math]::Min($i + 11, $w.Count - 1))] -join ' ') + "`n" }
    $out += "};`n"
}
[IO.File]::WriteAllText("$PSScriptRoot/../src/own_body_spv.h", $out)
