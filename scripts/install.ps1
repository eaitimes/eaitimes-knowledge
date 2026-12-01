& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    if ($env:OS -ne 'Windows_NT') { throw 'Run this installer in Windows PowerShell.' }

    $cpu = [Environment]::GetEnvironmentVariable('PROCESSOR_ARCHITECTURE', 'Machine')
    switch ($cpu) {
        'AMD64' { $arch = 'x64' }
        'ARM64' { $arch = 'arm64' }
        default { throw "Unsupported Windows architecture: $cpu" }
    }

    $repo = 'eaitimes/eaitimes-knowledge'
    $now = [DateTime]::UtcNow.Ticks
    $release = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest?install_check=$now"
    $tag = $release.tag_name
    if ($tag -notmatch '^v[0-9]+\.[0-9]+\.[0-9]+$') { throw 'Invalid release version.' }
    $name = "knowledge-cli-$tag-windows-$arch.zip"
    $base = "https://github.com/$repo/releases/download/$tag"

    $dir = $env:KNOWLEDGE_INSTALL_DIR
    if (!$dir) { $dir = Join-Path $env:LOCALAPPDATA 'Programs\knowledge-cli' }
    $dir = [IO.Directory]::CreateDirectory($dir).FullName
    $target = Join-Path $dir 'knowledge-cli.exe'
    $work = Join-Path $dir ([Guid]::NewGuid().ToString())
    [void][IO.Directory]::CreateDirectory($work)
    try {
        $zip = Join-Path $work $name
        $sums = Join-Path $work 'SHA256SUMS.txt'
        Invoke-WebRequest -UseBasicParsing "$base/SHA256SUMS.txt" -OutFile $sums
        $pattern = '^([0-9a-fA-F]{64})\s+\*?' + [regex]::Escape($name) + '$'
        $entries = @(Select-String -LiteralPath $sums -Pattern $pattern)
        if ($entries.Count -ne 1) { throw "Missing or ambiguous checksum for $name." }
        Invoke-WebRequest -UseBasicParsing "$base/$name" -OutFile $zip
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne $entries[0].Matches[0].Groups[1].Value) {
            throw 'Archive checksum verification failed.'
        }
        Expand-Archive -LiteralPath $zip -DestinationPath $work
        $exe = Join-Path $work 'knowledge-cli.exe'
        & $exe --help | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'The downloaded CLI could not start.' }
        if ([IO.File]::Exists($target)) {
            [IO.File]::Replace($exe, $target, (Join-Path $work 'previous.exe'))
        } else {
            [IO.File]::Move($exe, $target)
        }
    } finally {
        Remove-Item -LiteralPath $work -Recurse -Force
    }

    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($userPath -split ';') -notcontains $dir) {
        [Environment]::SetEnvironmentVariable('Path', "$dir;$userPath", 'User')
    }
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
    Write-Host "Installed $tag to $target"
}
