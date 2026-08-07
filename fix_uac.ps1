# fix_uac.ps1 - Removes the Run-as-Administrator flag from the APEX desktop shortcut

$desktopPath = [System.Environment]::GetFolderPath('Desktop')
$shortcuts = Get-ChildItem "$desktopPath\*.lnk" | Where-Object { $_.Name -match 'APEX' }

if (-not $shortcuts) {
    Write-Host 'ERROR: APEX shortcut not found on Desktop.' -ForegroundColor Red
    exit 1
}

foreach ($sc in $shortcuts) {
    $path = $sc.FullName
    Write-Host "Fixing: $path" -ForegroundColor Cyan
    $bytes = [System.IO.File]::ReadAllBytes($path)
    $bytes[21] = $bytes[21] -band 0xDF
    [System.IO.File]::WriteAllBytes($path, $bytes)
    Write-Host 'Done - UAC flag removed.' -ForegroundColor Green
}

Write-Host 'APEX will now open without the UAC popup!' -ForegroundColor Green
