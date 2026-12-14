<#
.SYNOPSIS
  Pegasus - cria o atalho na Área de Trabalho e gerencia a inicialização com o Windows.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\install_shortcuts.ps1
  powershell -ExecutionPolicy Bypass -File scripts\install_shortcuts.ps1 -EnableStartup
  powershell -ExecutionPolicy Bypass -File scripts\install_shortcuts.ps1 -DisableStartup

  Sem parâmetros: cria Pegasus.lnk na Área de Trabalho.
  -EnableStartup / -DisableStartup: só gerencia o atalho em shell:startup (use -Desktop para também criar o da Área de Trabalho).
#>
[CmdletBinding()]
param(
    [switch]$EnableStartup,
    [switch]$DisableStartup,
    [switch]$Desktop
)

$ErrorActionPreference = 'Stop'

if ($EnableStartup -and $DisableStartup) {
    Write-Error 'Use apenas um: -EnableStartup ou -DisableStartup.'
    exit 2
}

$ScriptsDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir    = Split-Path -Parent $ScriptsDir
$VbsPath    = Join-Path $ScriptsDir 'launch_pegasus.vbs'
$Wscript    = Join-Path $env:WINDIR 'System32\wscript.exe'
$IconPath   = Join-Path $RootDir 'static\pegasus.ico'
$EdgePath   = Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'

if (-not (Test-Path -LiteralPath $VbsPath)) {
    Write-Error "launch_pegasus.vbs não encontrado em $VbsPath"
    exit 1
}

function New-PegasusShortcut {
    param(
        [Parameter(Mandatory)] [string]$LinkPath,
        [string]$ExtraArgs = ''
    )
    $folder = Split-Path -Parent $LinkPath
    if (-not (Test-Path -LiteralPath $folder)) {
        New-Item -ItemType Directory -Path $folder -Force | Out-Null
    }
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut($LinkPath)
    $lnk.TargetPath = $Wscript
    $lnk.Arguments = ('//nologo "{0}" {1}' -f $VbsPath, $ExtraArgs).Trim()
    $lnk.WorkingDirectory = $RootDir
    $lnk.Description = 'Pegasus - secretária pessoal de brainstorm, memória e decisões'
    $lnk.WindowStyle = 7
    if (Test-Path -LiteralPath $IconPath) {
        $lnk.IconLocation = "$IconPath,0"
    } elseif (Test-Path -LiteralPath $EdgePath) {
        $lnk.IconLocation = "$EdgePath,0"
    } else {
        $lnk.IconLocation = "$env:WINDIR\System32\shell32.dll,43"
    }
    $lnk.Save()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($shell) | Out-Null
    Write-Output "Atalho criado: $LinkPath"
}

$StartupDir  = [Environment]::GetFolderPath('Startup')
if (-not $StartupDir) {
    $StartupDir = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup'
}
$StartupLink = Join-Path $StartupDir 'Pegasus.lnk'

try {
    if ($EnableStartup) {
        New-PegasusShortcut -LinkPath $StartupLink -ExtraArgs '--daemon-only'
    }
    if ($DisableStartup) {
        if (Test-Path -LiteralPath $StartupLink) {
            Remove-Item -LiteralPath $StartupLink -Force
            Write-Output "Inicialização automática removida: $StartupLink"
        } else {
            Write-Output 'Inicialização automática já estava desligada.'
        }
    }
    if ($Desktop -or (-not $EnableStartup -and -not $DisableStartup)) {
        $DesktopDir = [Environment]::GetFolderPath('Desktop')
        New-PegasusShortcut -LinkPath (Join-Path $DesktopDir 'Pegasus.lnk')
    }
    exit 0
} catch {
    Write-Error ("Falha: " + $_.Exception.Message)
    exit 1
}
