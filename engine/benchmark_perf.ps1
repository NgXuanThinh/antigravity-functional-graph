<#
.SYNOPSIS
  Antigravity Function Mapper v2 — Host Performance & Quota Evaluator (Windows PowerShell)
.DESCRIPTION
  Measures actual DIAGRAM.md, .antigravity/maps/*.md, cache.json, stale line-link rate,
  and computes Gemini 4 Hydrogen (Medium) token & USD cost estimates for Create, Update, and Cold-Start.
  Works directly on Windows host with ZERO external dependencies (no Python/Node required).
.EXAMPLE
  .\engine\benchmark_perf.ps1 -ProjectPath "D:\WorkSpace\extension_app\brower_agent"
  .\engine\benchmark_perf.ps1 -ProjectPath "D:\WorkSpace\extension_app\brower_agent" -Label "AFTER_V2" -OutJson ".\bench_after.json"
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$ProjectPath,
    [string]$Label = "SNAPSHOT",
    [string]$OutJson = ""
)

$root = (Resolve-Path $ProjectPath).Path
$agDir = Join-Path $root ".antigravity"

function Est-Tokens([int]$chars, [double]$ratio = 3.6) {
    return [math]::Round($chars / $ratio)
}

function Calc-HydrogenMedium {
    param([int]$BasePrompt, [int[]]$FreshIn, [int[]]$VisOut, [int[]]$Think)
    $prefix = $BasePrompt
    $freshTot = $BasePrompt
    $cachedTot = 0
    $voTot = 0
    $thTot = 0
    for ($i = 0; $i -lt $FreshIn.Count; $i++) {
        if ($i -gt 0) { $cachedTot += $prefix }
        $freshTot += $FreshIn[$i]
        $voTot += $VisOut[$i]
        $thTot += $Think[$i]
        $prefix += $FreshIn[$i] + $VisOut[$i]
    }
    $outTot = $voTot + $thTot
    $inTot = $freshTot + $cachedTot
    $costCached = ($freshTot / 1e6) * 1.50 + ($cachedTot / 1e6) * 0.075 + ($outTot / 1e6) * 7.50
    $costNoCache = ($inTot / 1e6) * 1.50 + ($outTot / 1e6) * 7.50
    return [ordered]@{
        turns          = $FreshIn.Count
        freshInput     = $freshTot
        cachedInput    = $cachedTot
        totalInput     = $inTot
        visibleOutput  = $voTot
        thinkingOutput = $thTot
        totalOutput    = $outTot
        totalTokens    = $inTot + $outTot
        costCachedUSD  = [math]::Round($costCached, 4)
        costNoCacheUSD = [math]::Round($costNoCache, 4)
    }
}

# 1. Measure source code files
$codeFiles = Get-ChildItem -Path $root -Recurse -File | Where-Object {
    $_.Extension -in @(".py", ".js", ".ts", ".jsx", ".tsx", ".go") -and
    $_.FullName -notmatch '\\(\.git|node_modules|venv|\.venv|__pycache__|\.pytest_cache|\.antigravity|dist|build|\.next|logs|tests|test|__tests__)\\'
}
$totalCodeChars = 0
$totalCodeLines = 0
foreach ($f in $codeFiles) {
    $txt = [System.IO.File]::ReadAllText($f.FullName, [System.Text.Encoding]::UTF8)
    $totalCodeChars += $txt.Length
    $totalCodeLines += ($txt -split "`r?`n").Count
}
$totalCodeTokens = Est-Tokens $totalCodeChars

# 2. Measure DIAGRAM.md + Tier-2 maps + cache.json
$diagPath = Join-Path $root "DIAGRAM.md"
$diagChars = if (Test-Path $diagPath) { ([System.IO.File]::ReadAllText($diagPath, [System.Text.Encoding]::UTF8)).Length } else { 0 }
$diagLines = if (Test-Path $diagPath) { ([System.IO.File]::ReadAllLines($diagPath, [System.Text.Encoding]::UTF8)).Count } else { 0 }
$diagTokens = Est-Tokens $diagChars

$mapsDir = Join-Path $agDir "maps"
$mapFiles = if (Test-Path $mapsDir) { Get-ChildItem -Path $mapsDir -Filter "*.md" -File } else { @() }
$mapTokenList = @()
foreach ($mf in $mapFiles) {
    $mc = ([System.IO.File]::ReadAllText($mf.FullName, [System.Text.Encoding]::UTF8)).Length
    $mapTokenList += (Est-Tokens $mc)
}
$avgMapTokens = if ($mapTokenList.Count -gt 0) { [math]::Round(($mapTokenList | Measure-Object -Average).Average) } else { 0 }
$isTwoTier = ($mapFiles.Count -gt 0)
$coldStartTokens = if ($isTwoTier) { $diagTokens + $avgMapTokens } else { $diagTokens }

$cachePath = Join-Path $agDir "cache.json"
$cacheChars = if (Test-Path $cachePath) { ([System.IO.File]::ReadAllText($cachePath, [System.Text.Encoding]::UTF8)).Length } else { 0 }
$cacheTokens = Est-Tokens $cacheChars

# 3. Measure Stale Line Links in DIAGRAM.md and maps/*.md
$mdTargets = @()
if (Test-Path $diagPath) { $mdTargets += $diagPath }
foreach ($mf in $mapFiles) { $mdTargets += $mf.FullName }

$linkRegex = [regex]'\[([^\]]+)\]\(file:///[^)]+?/([^/)]+\.(?:py|js|ts|jsx|tsx|go))#L(\d+)-L(\d+)\)'
$totalLinks = 0
$staleLinks = 0
$fileCache = @{}

foreach ($mdPath in $mdTargets) {
    $mdText = [System.IO.File]::ReadAllText($mdPath, [System.Text.Encoding]::UTF8)
    $relRegex = [regex]'\[([^\]]+)\]\(file:///[^)]*?([a-zA-Z0-9_\-./]+\.(?:py|js|ts|jsx|tsx|go))#L(\d+)-L(\d+)\)'
    foreach ($m in $relRegex.Matches($mdText)) {
        $labelText = $m.Groups[1].Value
        $rawRel = $m.Groups[2].Value
        $sLine = [int]$m.Groups[3].Value

        # Find matching local file by suffix
        $candidate = $codeFiles | Where-Object { $_.FullName.Replace('\', '/').EndsWith($rawRel) } | Select-Object -First 1
        if (-not $candidate) { continue }
        $totalLinks++
        if (-not $fileCache.ContainsKey($candidate.FullName)) {
            $fileCache[$candidate.FullName] = [System.IO.File]::ReadAllLines($candidate.FullName, [System.Text.Encoding]::UTF8)
        }
        $flines = $fileCache[$candidate.FullName]
        $shortSym = (($labelText -replace '\(.*$', '') -split '\.')[-1].Trim()
        # Check startLine or within +3 lines (decorators)
        $matched = $false
        for ($off = 0; $off -le 3; $off++) {
            $idx = $sLine - 1 + $off
            if ($idx -ge 0 -and $idx -lt $flines.Count -and $flines[$idx] -match [regex]::Escape($shortSym)) {
                $matched = $true
                break
            }
        }
        if (-not $matched) { $staleLinks++ }
    }
}
$staleRatePct = if ($totalLinks -gt 0) { [math]::Round(($staleLinks / $totalLinks) * 100, 1) } else { 0.0 }

# 4. Estimate Cold-Start 10-session cost (6 turns/session)
$cold10Fresh = $coldStartTokens * 10
$cold10Cached = $coldStartTokens * 5 * 10
$cold10CostUSD = [math]::Round(($cold10Fresh / 1e6) * 1.50 + ($cold10Cached / 1e6) * 0.075, 4)

$report = [ordered]@{
    label           = $Label
    measuredAt      = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    projectPath     = $root
    model           = "gemini-4-hydrogen (medium)"
    codebase        = [ordered]@{
        prodFiles  = $codeFiles.Count
        prodLines  = $totalCodeLines
        prodChars  = $totalCodeChars
        prodTokens = $totalCodeTokens
    }
    diagram         = [ordered]@{
        mode            = if ($isTwoTier) { "2-Tier Static Markdown" } else { "1-Tier Single DIAGRAM.md" }
        diagramLines    = $diagLines
        diagramTokens   = $diagTokens
        tier2MapCount   = $mapFiles.Count
        avgTier2Tokens  = $avgMapTokens
        coldStartTokens = $coldStartTokens
        cacheTokens     = $cacheTokens
    }
    accuracy        = [ordered]@{
        totalLineLinks = $totalLinks
        staleLineLinks = $staleLinks
        staleRatePct   = $staleRatePct
    }
    coldStart10Sess = [ordered]@{
        totalInputProcessed = $cold10Fresh + $cold10Cached
        costCachedUSD       = $cold10CostUSD
    }
}

Write-Output "=================================================================="
Write-Output "  ANTIGRAVITY MAPPER PERFORMANCE REPORT [$Label]"
Write-Output "=================================================================="
Write-Output ("Project           : {0}" -f $root)
Write-Output ("Production Code   : {0} files | {1:N0} lines | ~{2:N0} tokens" -f $codeFiles.Count, $totalCodeLines, $totalCodeTokens)
Write-Output ("Diagram Mode      : {0}" -f $report.diagram.mode)
Write-Output ("DIAGRAM.md Size   : {0} lines | ~{1:N0} tokens" -f $diagLines, $diagTokens)
if ($isTwoTier) {
    Write-Output ("Tier-2 Maps       : {0} files | avg ~{1:N0} tokens/module" -f $mapFiles.Count, $avgMapTokens)
}
Write-Output ("Cold-Start Load   : ~{0:N0} tokens/session (10 sessions cost w/ cache: `${1:F4})" -f $coldStartTokens, $cold10CostUSD)
Write-Output ("cache.json Size   : ~{0:N0} tokens" -f $cacheTokens)
Write-Output ("Line-Link Health  : {0} stale / {1} links ({2}% stale)" -f $staleLinks, $totalLinks, $staleRatePct)
Write-Output "=================================================================="

if ($OutJson) {
    $report | ConvertTo-Json -Depth 6 | Set-Content -Path $OutJson -Encoding UTF8
    Write-Output "Saved JSON report to: $OutJson"
}
