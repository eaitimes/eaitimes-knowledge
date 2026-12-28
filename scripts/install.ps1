param([switch]$ScheduledUpdate)

& {
    param($IsScheduled)
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    if ($env:OS -ne 'Windows_NT') { throw 'Run this installer in Windows PowerShell.' }

    $repo = 'eaitimes/eaitimes-knowledge'
    $stateDir = Join-Path $env:LOCALAPPDATA 'knowledge-cli-updater'
    $taskUser = [Security.Principal.WindowsIdentity]::GetCurrent()
    $taskName = 'EAI Times Knowledge CLI Update ' + $taskUser.User.Value
    $mode = $env:KNOWLEDGE_AUTO_UPDATE
    if ($IsScheduled) { $mode = '' }
    if ($mode -eq 'disable') {
        if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
        }
        return
    }

    $skillDir = $env:KNOWLEDGE_SKILL_DIR
    $dir = $env:KNOWLEDGE_INSTALL_DIR
    if ($IsScheduled) {
        $settings = Get-Content -LiteralPath (Join-Path $stateDir 'settings.json') -Raw | ConvertFrom-Json
        $dir = $settings.cliDir
        $skillDir = $settings.skillDir
    }
    if (!$dir) { $dir = Join-Path $env:LOCALAPPDATA 'Programs\knowledge-cli' }
    if ($mode -eq 'enable' -and !$skillDir) {
        $skillDir = Join-Path $env:USERPROFILE '.agents\skills\jushijiyuan-knowledge'
    }
    $dir = [IO.Directory]::CreateDirectory($dir).FullName
    if ($skillDir) { $skillDir = [IO.Path]::GetFullPath($skillDir) }

    function Test-InstalledVersion($File, $Marker, $Version) {
        return [IO.File]::Exists($File) -and [IO.File]::Exists($Marker) -and
            ([IO.File]::ReadAllText($Marker).Trim() -eq $Version)
    }

    function Get-VerifiedArchive($Name) {
        $pattern = '^([0-9a-fA-F]{64})\s+\*?' + [regex]::Escape($Name) + '$'
        $entries = @(Select-String -LiteralPath $sums -Pattern $pattern)
        if ($entries.Count -ne 1) { throw "Missing or ambiguous checksum for $Name." }
        $download = Join-Path $work $Name
        Invoke-WebRequest -UseBasicParsing "$base/$Name" -OutFile $download
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $download).Hash -ne $entries[0].Matches[0].Groups[1].Value) {
            throw "Archive checksum verification failed: $Name."
        }
        return $download
    }

    function Install-StagedFile($Staged, $Target) {
        if ([IO.File]::Exists($Target)) {
            [IO.File]::Replace($Staged, $Target, [NullString]::Value)
        } else {
            [IO.File]::Move($Staged, $Target)
        }
    }

    $cpu = [Environment]::GetEnvironmentVariable('PROCESSOR_ARCHITECTURE', 'Machine')
    switch ($cpu) {
        'AMD64' { $arch = 'x64' }
        'ARM64' { $arch = 'arm64' }
        default { throw "Unsupported Windows architecture: $cpu" }
    }

    $now = [DateTime]::UtcNow.Ticks
    $release = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest?install_check=$now"
    $tag = $release.tag_name
    if ($tag -notmatch '^v[0-9]+\.[0-9]+\.[0-9]+$') { throw 'Invalid release version.' }
    $name = "knowledge-cli-$tag-windows-$arch.zip"
    $base = "https://github.com/$repo/releases/download/$tag"

    $target = Join-Path $dir 'knowledge-cli.exe'
    $cliMarker = Join-Path $dir '.knowledge-cli-version'
    $updateCli = !$IsScheduled -or !(Test-InstalledVersion $target $cliMarker $tag)
    $updateSkill = $false
    if ($skillDir) {
        $skillTarget = Join-Path $skillDir 'SKILL.md'
        $skillMarker = Join-Path $skillDir '.knowledge-skill-version'
        $updateSkill = !(Test-InstalledVersion $skillTarget $skillMarker $tag)
    }
    if (!$updateCli -and !$updateSkill) { return }

    $work = Join-Path $dir ([Guid]::NewGuid().ToString())
    [void][IO.Directory]::CreateDirectory($work)
    $skillStage = $null
    try {
        $sums = Join-Path $work 'SHA256SUMS.txt'
        Invoke-WebRequest -UseBasicParsing "$base/SHA256SUMS.txt" -OutFile $sums
        if ($updateCli) {
            $zip = Get-VerifiedArchive $name
            Expand-Archive -LiteralPath $zip -DestinationPath $work
            $exe = Join-Path $work 'knowledge-cli.exe'
            & $exe --help | Out-Null
            if ($LASTEXITCODE -ne 0) { throw 'The downloaded CLI could not start.' }
        }
        if ($updateSkill) {
            $skillZip = Get-VerifiedArchive "jushijiyuan-knowledge-skill-$tag.zip"
            $extracted = Join-Path $work 'skill'
            Expand-Archive -LiteralPath $skillZip -DestinationPath $extracted
            $skillFile = Join-Path $extracted 'SKILL.md'
            if (!(Select-String -LiteralPath $skillFile -Pattern '^name: jushijiyuan-knowledge$' -Quiet)) {
                throw 'The Skill package has an unexpected name.'
            }
            [void][IO.Directory]::CreateDirectory($skillDir)
            $skillStage = Join-Path $skillDir ('.SKILL.' + [Guid]::NewGuid())
            [IO.File]::Copy($skillFile, $skillStage)
        }
        if ($updateCli) {
            Install-StagedFile $exe $target
            [IO.File]::WriteAllText($cliMarker, $tag)
            Write-Host "Installed $tag to $target"
        }
        if ($updateSkill) {
            Install-StagedFile $skillStage $skillTarget
            [IO.File]::WriteAllText($skillMarker, $tag)
            Write-Host "Installed $tag Skill to $skillDir"
        }
    } finally {
        if ($skillStage -and [IO.File]::Exists($skillStage)) {
            Remove-Item -LiteralPath $skillStage -Force
        }
        Remove-Item -LiteralPath $work -Recurse -Force
    }

    if ($IsScheduled) { return }
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($userPath -split ';') -notcontains $dir) {
        [Environment]::SetEnvironmentVariable('Path', "$dir;$userPath", 'User')
    }
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
    if ($mode -eq 'enable') {
        [void][IO.Directory]::CreateDirectory($stateDir)
        $configFile = Join-Path $stateDir 'settings.json'
        @{ cliDir = $dir; skillDir = $skillDir } | ConvertTo-Json | Set-Content -LiteralPath $configFile -Encoding UTF8
        $installer = Join-Path $stateDir 'install.ps1'
        $installerContent = (Invoke-WebRequest -UseBasicParsing "https://raw.githubusercontent.com/$repo/main/scripts/install.ps1?install_check=$now").Content
        [IO.File]::WriteAllText("$installer.new", $installerContent)
        Install-StagedFile "$installer.new" $installer
        $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File `"$installer`" -ScheduledUpdate"
        $triggers = @(
            New-ScheduledTaskTrigger -AtLogOn -User $taskUser.Name
            New-ScheduledTaskTrigger -Daily -At '03:00'
        )
        $principal = New-ScheduledTaskPrincipal -UserId $taskUser.Name -LogonType Interactive -RunLevel Limited
        $taskSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
        Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggers -Principal $principal -Settings $taskSettings -Force | Out-Null
        Write-Host 'Automatic updates enabled for Knowledge CLI and its Skill.'
    }
} $ScheduledUpdate
