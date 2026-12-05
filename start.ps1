# RailGuard One Command
# Type: .\start.ps1  in VS Code PowerShell
# One command: starts all 12 services

# Start the bash script and keep this window open
bash ./startall.sh

# Keep PowerShell alive after script exits
Write-Host "Services running. Press Ctrl+C to stop."
while ($true) { Start-Sleep -Seconds 10 }