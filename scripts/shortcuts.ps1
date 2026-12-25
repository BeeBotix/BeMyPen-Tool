# Creates or removes the BeMyPen shortcuts (Desktop, Start menu) and the optional autostart entry.
param([ValidateSet("install", "remove", "autostart-on", "autostart-off")][string]$Action = "install")

$root = Split-Path -Parent $PSScriptRoot
$places = @(
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "BeMyPen.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "BeMyPen.lnk")
)
$autostart = Join-Path ([Environment]::GetFolderPath("Startup")) "BeMyPen.lnk"

function New-BeMyPenShortcut([string]$path, [string]$arguments) {
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = Join-Path $root ".venv\Scripts\pythonw.exe"
    $link.Arguments = $arguments
    $link.WorkingDirectory = $root
    $link.IconLocation = Join-Path $root "bemypen\assets\logo.ico"
    $link.Description = "BeMyPen - local notes for online meetings and classes"
    $link.Save()
}

switch ($Action) {
    "remove" {
        foreach ($path in $places + $autostart) {
            if (Test-Path $path) { Remove-Item $path -Force }
        }
        Write-Host "  Shortcuts removed."
    }
    "autostart-on" {
        New-BeMyPenShortcut $autostart "-m bemypen --tray"
        Write-Host "  BeMyPen now starts with Windows (hidden in the tray)."
    }
    "autostart-off" {
        if (Test-Path $autostart) { Remove-Item $autostart -Force }
        Write-Host "  BeMyPen no longer starts with Windows."
    }
    default {
        foreach ($path in $places) { New-BeMyPenShortcut $path "-m bemypen" }
        Write-Host "  Shortcuts created on the Desktop and in the Start menu."
    }
}
