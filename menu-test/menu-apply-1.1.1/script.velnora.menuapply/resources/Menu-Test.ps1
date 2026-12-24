param([ValidateSet('Install','Update','Restore','RestorePrevious')][string]$Mode = 'Install', [switch]$WaitForKodi, [switch]$KeepWindowOpen)
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:APPDATA 'Kodi'
$backup = Join-Path $env:APPDATA 'Kodi.Velnora-Original'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$stage = Join-Path $env:APPDATA ("Kodi.Velnora-Staging-" + $stamp)
$overlay = Join-Path $PSScriptRoot 'overlay'

function Assert-KodiClosed {
    if (Get-Process -Name 'kodi' -ErrorAction SilentlyContinue) {
        throw 'Close Kodi completely, then run this command again. No files have been switched.'
    }
}
function Move-KodiFolder([string]$From, [string]$To) {
    if (-not (Test-Path -LiteralPath $From -PathType Container)) { throw "Missing folder: $From" }
    if (Test-Path -LiteralPath $To) { throw "Destination already exists: $To" }
    # Directory move inside APPDATA is a rename, preserving the original contents.
    [System.IO.Directory]::Move($From, $To)
}
function Finish([int]$ExitCode) {
    if ($WaitForKodi) {
        try {
            Set-Content -LiteralPath (Join-Path $PSScriptRoot 'result.txt') -Value ("Mode: " + $Mode + "; Exit: " + $ExitCode) -Encoding UTF8
        } catch { }
    }
    if ($KeepWindowOpen) {
        Write-Host ''
        [void](Read-Host 'Press Enter to close this window')
    }
    exit $ExitCode
}
try {
    if ($WaitForKodi) {
        Write-Host 'Waiting for Kodi to close completely...'
        $deadline = (Get-Date).AddSeconds(180)
        while ((Get-Process -Name 'kodi' -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
            Start-Sleep -Seconds 1
        }
    }
    Assert-KodiClosed
    if ($Mode -eq 'Restore' -or $Mode -eq 'RestorePrevious') {
        $restoreFrom = $backup
        if ($Mode -eq 'RestorePrevious') {
            $previous = Get-ChildItem -LiteralPath $env:APPDATA -Directory -Filter 'Kodi.Velnora-Test-Previous-*' |
                Sort-Object Name -Descending | Select-Object -First 1
            if ($null -eq $previous) { throw 'No previous test folder was found.' }
            $restoreFrom = $previous.FullName
        }
        if (-not (Test-Path -LiteralPath $restoreFrom -PathType Container)) { throw 'No matching backup folder was found.' }
        $oldTest = Join-Path $env:APPDATA ("Kodi.Velnora-Test-" + $stamp)
        if (Test-Path -LiteralPath $root) { Move-KodiFolder $root $oldTest }
        try { Move-KodiFolder $restoreFrom $root }
        catch {
            if ((Test-Path -LiteralPath $oldTest) -and -not (Test-Path -LiteralPath $root)) { Move-KodiFolder $oldTest $root }
            throw
        }
        Write-Host "Kodi folder restored: $root" -ForegroundColor Green
        if (Test-Path -LiteralPath $oldTest) { Write-Host "Test copy preserved: $oldTest" }
        Write-Host 'Open Kodi normally.'
        Finish 0
    }

    if (-not (Test-Path -LiteralPath $root -PathType Container)) { throw "Kodi data folder not found: $root" }
    if ($Mode -eq 'Install' -and (Test-Path -LiteralPath $backup)) { throw 'An original backup already exists. Choose the menu update; this installer will never overwrite it.' }
    if ($Mode -eq 'Update' -and -not (Test-Path -LiteralPath $backup -PathType Container)) { throw 'The original backup is missing. No changes were made.' }
    if (-not (Test-Path -LiteralPath $overlay -PathType Container)) { throw 'The staged menu overlay is missing. Reinstall the Velnora Menu Test add-on.' }
    $required = @(
        'skin.aeon.nox.silvo','script.skinshortcuts',
        'plugin.video.RomyLive','plugin.video.playlistbee','plugin.video.griffin.TV.mac',
        'plugin.video.alivegr','plugin.video.alphatv.gr','plugin.video.antenna.gr',
        'plugin.video.ert.gr','plugin.video.megatv.com','plugin.video.skai.gr','plugin.video.star.gr',
        'plugin.video.GreekTV','plugin.video.ontv','plugin.video.vav','plugin.video.vavooto',
        'plugin.video.wltvhelper','plugin.video.atlas','plugin.video.cartoonsgr','plugin.video.sporthdme'
    )
    $missing = @($required | Where-Object { -not (Test-Path -LiteralPath (Join-Path $root ("addons\" + $_ + "\addon.xml")) -PathType Leaf) })
    if ($missing.Count -gt 0) { throw ("This is not the inspected Kodi setup. Missing add-ons: " + ($missing -join ', ')) }
    [xml]$settings = Get-Content -LiteralPath (Join-Path $root 'userdata\guisettings.xml') -Raw
    $skin = $settings.SelectSingleNode("//setting[@id='lookandfeel.skin']")
    if ($null -eq $skin -or $skin.InnerText -ne 'skin.aeon.nox.silvo') { throw 'The active skin is not Aeon Nox: SiLVO. No changes were made.' }
    # Stage a separate folder. Retain the whole original intact; omit only regenerable
    # installation packages/temp folders from the test copy to avoid wasted space.
    Write-Host 'Creating the complete test copy. This can take a few minutes...'
    $skip = @((Join-Path $root 'addons\packages'),(Join-Path $root 'addons\temp'),(Join-Path $root 'temp'),(Join-Path $root 'cache'))
    & robocopy.exe $root $stage /E /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD $skip
    if ($LASTEXITCODE -ge 8) { throw "Copy failed (robocopy exit $LASTEXITCODE). Original remains untouched. Staging folder: $stage" }
    & robocopy.exe $overlay $stage /E /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP
    if ($LASTEXITCODE -ge 8) { throw "Menu overlay failed. Original remains untouched. Staging folder: $stage" }
    # Hash files are generated; removing only the staged hash lets Kodi refresh the
    # native menu cache. The test already contains a matching startup include.
    $hash = Join-Path $stage 'userdata\addon_data\script.skinshortcuts\skin.aeon.nox.silvo.hash'
    if (Test-Path -LiteralPath $hash) { Remove-Item -LiteralPath $hash -Force }
    [xml]$newMenu = Get-Content -LiteralPath (Join-Path $stage 'userdata\addon_data\script.skinshortcuts\mainmenu.DATA.xml') -Raw
    $labels = @($newMenu.shortcuts.shortcut | Select-Object -ExpandProperty label)
    if ($labels[0] -ne 'TV' -or $labels[1] -ne 'MOVIES' -or $labels[2] -ne 'SERIES' -or $labels[3] -ne 'KIDS' -or $labels[4] -ne 'SPORTS') { throw 'Test menu verification failed before switching folders.' }
    $tvAction = $newMenu.shortcuts.shortcut[0].action
    if ($tvAction -notmatch 'plugin://script.velnora.menutest/\?view=tv') { throw 'Direct TV menu verification failed.' }
    $faveAction = $newMenu.shortcuts.shortcut[5].action
    if ($faveAction -notmatch 'plugin://script.velnora.menutest/\?view=favourites') { throw 'Favourites menu verification failed.' }
    if (-not (Test-Path -LiteralPath (Join-Path $stage 'userdata\keymaps\zzzz_velnora_menu_exit.xml'))) { throw 'Exit keymap verification failed.' }
    if (-not (Test-Path -LiteralPath (Join-Path $stage 'addons\script.velnora.menutest\directory.py'))) { throw 'Directory add-on verification failed.' }
    $marker = Join-Path $stage 'userdata\addon_data\script.velnora.menuapply\applied-version.txt'
    New-Item -ItemType Directory -Path (Split-Path -Parent $marker) -Force | Out-Null
    Set-Content -LiteralPath $marker -Value '1.1.1' -Encoding UTF8
    Assert-KodiClosed
    # Switch only after all copies and validation succeed; immediately roll back if
    # the second rename fails. No original data is deleted or overwritten.
    $keep = $backup
    if ($Mode -eq 'Update') { $keep = Join-Path $env:APPDATA ("Kodi.Velnora-Test-Previous-" + $stamp) }
    Move-KodiFolder $root $keep
    try { Move-KodiFolder $stage $root }
    catch {
        if (-not (Test-Path -LiteralPath $root)) { Move-KodiFolder $keep $root }
        throw
    }
    Write-Host 'VELNORA MENU TEST 1.1.1 INSTALLED.' -ForegroundColor Green
    Write-Host "Original folder preserved at: $backup"
    if ($Mode -eq "Update") { Write-Host "Previous test preserved at: $keep" }
    Write-Host 'Open Kodi normally. To undo, run Velnora Menu Apply in Program add-ons and select Restore original.'
    Finish 0
}
catch {
    Write-Host ("ERROR: " + $_.Exception.Message) -ForegroundColor Red
    Write-Host 'No automatic deletion of your original or staging folders is performed.'
    Finish 1
}
