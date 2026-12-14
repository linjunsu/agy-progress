# 在项目根目录执行，检查不读取实际会话。
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    uvx ruff check --ignore-noqa .
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    python -B -m unittest -v
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
finally {
    Pop-Location
}
