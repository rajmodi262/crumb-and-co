# Clear console
Clear-Host

Write-Host "🍰 Crumb & Co. — Project Starter Button" -ForegroundColor Yellow
Write-Host "========================================" -ForegroundColor Yellow

# Step 1: Install Python dependencies
Write-Host ""
Write-Host "[1/5] Installing Python dependencies..." -ForegroundColor Cyan
pip install -r requirements.txt
playwright install chromium

# Step 2: Install Frontend npm dependencies
Write-Host ""
Write-Host "[2/5] Installing npm dependencies..." -ForegroundColor Cyan
Set-Location -Path "D:\RajFiles\TRAPEZIUM AI PROJECT\frontend"
npm install
Set-Location -Path "D:\RajFiles\TRAPEZIUM AI PROJECT"

# Step 3: Kill existing port holders (3000 & 8000)
Write-Host ""
Write-Host "[3/5] Clearing ports 3000 and 8000..." -ForegroundColor Cyan
$ports = @(3000, 8000)
foreach ($port in $ports) {
    $connections = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
    if ($connections) {
        foreach ($conn in $connections) {
            $owningPid = $conn.OwningProcess
            $proc = Get-Process -Id $owningPid -ErrorAction SilentlyContinue
            if ($proc) {
                Write-Host "Killing process '$($proc.ProcessName)' (PID: $owningPid) on port $port..." -ForegroundColor Red
                Stop-Process -Id $owningPid -Force -ErrorAction SilentlyContinue
            }
        }
    }
}
Write-Host "Ports 3000 and 8000 are clean and ready." -ForegroundColor Green

# Step 4: Launch FastAPI backend in new window
Write-Host ""
Write-Host "[4/5] Launching FastAPI backend server..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000"

# Step 5: Launch Next.js frontend in new window
Write-Host ""
Write-Host "[5/5] Launching Next.js dev server..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd frontend; npm run dev"

# Step 6: Wait and launch browser
Write-Host ""
Write-Host "Waiting 5 seconds for servers to initialize..." -ForegroundColor Yellow
Start-Sleep -Seconds 5
Write-Host "Opening dashboard in default browser..." -ForegroundColor Green
Start-Process "http://localhost:3000"

Write-Host ""
Write-Host "All steps completed! Server logs are in the new PowerShell windows." -ForegroundColor Green
