#Requires -RunAsAdministrator
<#
  Windows 10: WSL2 działa w trybie NAT (tryb mirrored wymaga Windows 11 22H2+), więc usługi
  w WSL nie są widoczne z LAN. Skrypt przekierowuje porty z IP laptopa w LAN do bieżącego IP WSL
  i dodaje regułę firewalla ograniczoną do sieci domowej.

  IP WSL zmienia się po każdym restarcie WSL — skrypt uruchamiaj przy logowaniu (zadanie
  harmonogramu, patrz docs/ROADMAP.md, Faza 0) i ręcznie po `wsl --shutdown`.

  Użycie (PowerShell jako administrator):
    powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\User\scripts\wsl-portproxy.ps1
#>
param(
  [int[]]  $Ports     = @(9090, 3100, 3000),   # Prometheus (remote write), Loki (push), Grafana
  [string] $Distro    = 'Ubuntu-24.04',
  [string] $LanPrefix = '192.168.10.',
  [string] $LanSubnet = '192.168.10.0/24'
)
$ErrorActionPreference = 'Stop'

# IP laptopa w LAN (nasłuchujemy tylko na nim, żeby nie kolidować z przekierowaniem localhost WSL)
$listen = (Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object { $_.IPAddress.StartsWith($LanPrefix) } |
  Select-Object -First 1).IPAddress
if (-not $listen) { throw "Brak adresu $LanPrefix* na laptopie — czy jesteś w sieci domowej?" }

# IP WSL (pierwszy adres z hostname -I to eth0 w sieci NAT WSL)
$wsl = ((wsl.exe -d $Distro -- hostname -I) -join ' ').Trim().Split(' ')[0]
if ($wsl -notmatch '^\d{1,3}(\.\d{1,3}){3}$') { throw "Nie udało się ustalić IP WSL: '$wsl'" }

foreach ($p in $Ports) {
  netsh interface portproxy delete v4tov4 listenport=$p listenaddress=$listen 2>$null | Out-Null
  netsh interface portproxy add v4tov4 listenport=$p listenaddress=$listen connectport=$p connectaddress=$wsl | Out-Null
}

$rule = 'WSL observability (LAN)'
if (-not (Get-NetFirewallRule -DisplayName $rule -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -DisplayName $rule -Direction Inbound -Action Allow -Protocol TCP `
    -LocalPort $Ports -RemoteAddress $LanSubnet -Profile Private | Out-Null
}

$profileName = (Get-NetConnectionProfile | Where-Object { $_.IPv4Connectivity -ne 'NoTraffic' } | Select-Object -First 1)
if ($profileName -and $profileName.NetworkCategory -ne 'Private') {
  Write-Warning "Sieć '$($profileName.Name)' ma profil $($profileName.NetworkCategory) — reguła działa tylko w profilu Private."
  Write-Warning "Zmień: Set-NetConnectionProfile -InterfaceAlias '$($profileName.InterfaceAlias)' -NetworkCategory Private"
}

Write-Host "LAN $listen -> WSL $wsl (porty: $($Ports -join ', '))"
netsh interface portproxy show v4tov4
