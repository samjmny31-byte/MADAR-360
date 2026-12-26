# Read-only inventory. Do not print config values, tokens or remote URLs.
$ErrorActionPreference = 'Stop'
$tools = 'codex','opencode','orca','plannotator','context-mode','skills','code','git','rustc','cargo','python','node','npm','cua-driver'
foreach ($item in $tools) {
    $found = Get-Command -Name $item -ErrorAction SilentlyContinue
    [pscustomobject]@{ Tool = $item; OnPath = [bool]$found }
}
$files = '.codex/config.toml','.codex/hooks.json','.config/opencode/opencode.json','.vscode/mcp.json','.claude/settings.json'
foreach ($file in $files) {
    $target = Join-Path $HOME $file
    if (Test-Path -LiteralPath $target -PathType Leaf) {
        $data = Get-Content -LiteralPath $target -Raw
        Write-Output ("{0} MCP={1} hooks={2}" -f $file,($data -match '(?i)mcp'),($data -match '(?i)hooks'))
    }
}
foreach ($dir in '.agents/skills','.codex/skills','.claude/skills','.config/opencode/skills') {
    $root = Join-Path $HOME $dir
    if (Test-Path -LiteralPath $root -PathType Container) {
        Get-ChildItem -LiteralPath $root -Directory | Where-Object { $_.Name -match 'superpowers|last30days|find-skills|design|context.mode|plannotator' } | Select-Object -ExpandProperty Name
    }
}
