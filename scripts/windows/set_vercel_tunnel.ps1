param(
    [Parameter(Mandatory = $true)]
    [string]$TunnelUrl
)

$ErrorActionPreference = "Stop"
$trimmed = $TunnelUrl.Trim().TrimEnd('/')
if ($trimmed -notmatch '^https://[a-zA-Z0-9.-]+$') {
    Write-Error "TunnelUrl must be a valid HTTPS origin (e.g. https://example.trycloudflare.com)."
}

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$vercelPath = Join-Path $repoRoot "frontend\vercel.json"

$config = [ordered]@{
    headers = @(
        [ordered]@{
            source = "/hostel-walkthrough/(.*)"
            headers = @(@{ key = "Cache-Control"; value = "public, max-age=31536000, immutable" })
        },
        [ordered]@{
            source = "/assets/(.*)"
            headers = @(@{ key = "Cache-Control"; value = "public, max-age=31536000, immutable" })
        }
    )
    rewrites = @(
        [ordered]@{
            source = "/api/:path*"
            destination = "$trimmed/api/:path*"
        },
        [ordered]@{
            source = "/health"
            destination = "$trimmed/health"
        },
        [ordered]@{
            source = "/ready"
            destination = "$trimmed/ready"
        },
        [ordered]@{
            source = "/((?!api/|health$|ready$|assets/|hostel-walkthrough/).*)"
            destination = "/index.html"
        }
    )
}

$json = ($config | ConvertTo-Json -Depth 6) + "`n"
$utf8NoBom = New-Object System.Text.UTF8Encoding $false
[System.IO.File]::WriteAllText($vercelPath, $json, $utf8NoBom)
Write-Host "Updated $vercelPath with same-origin proxy rewrites -> $trimmed (UTF-8 without BOM)"
