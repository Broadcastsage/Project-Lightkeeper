# Adds the project toolchain to PATH for the current PowerShell session.
# Usage:  . F:\Compilaciones\DestinyRising\toolchain\env.ps1
$tc = $PSScriptRoot
$env:PATH = "$tc\llvm\bin;$tc\cmake\bin;$tc\ninja;$env:PATH"
$env:CC = "clang"
$env:CXX = "clang++"
Write-Host "Toolchain DestinyRising: clang $((& clang --version)[0] -replace '.*version ([0-9.]+).*','$1'), cmake $((& cmake --version)[0] -replace '.*version ',''), ninja $(& ninja --version)"
