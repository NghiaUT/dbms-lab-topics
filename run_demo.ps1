#Requires -Version 5.1
<#
.SYNOPSIS
    Script điều phối Demo tổng hợp cho 5 Topics (CO3021 - Hệ Quản Trị Cơ Sở Dữ Liệu).
.DESCRIPTION
    Hỗ trợ chọn từng Topic (1..5) hoặc chạy liên tục tất cả các Topic.
    Mặc định dọn container và volume trước/sau mỗi Topic.
    -Rehearsal dùng Compose project riêng, giữ volume và đổi cổng MySQL thành 23306.
#>

param(
    [Parameter(Position = 0)]
    [ValidateSet("1", "2", "3", "4", "5", "all", "prepare", "clean", "menu")]
    [string]$Topic = "menu",

    [switch]$FullBenchmark,
    [switch]$Rehearsal
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUNBUFFERED = "1"

$RootDir = $PSScriptRoot
$Topic1Dir = Join-Path $RootDir "topic-1-data-storage-and-management"
$Topic2Dir = Join-Path $RootDir "topic-2-indexing"
$Topic3Dir = Join-Path $RootDir "topic-3-query-processing"
$Topic4Dir = Join-Path $RootDir "topic-4-transaction"
$Topic5Dir = Join-Path $RootDir "topic-5-concurrency\source_code"

function Write-Header([string]$Title) {
    Write-Host ""
    Write-Host ("=" * 78) -ForegroundColor Cyan
    Write-Host "  $Title" -ForegroundColor Yellow
    Write-Host ("=" * 78) -ForegroundColor Cyan
}

function Write-Step([string]$Message) {
    Write-Host "`n>>> $Message" -ForegroundColor Green
}

function Invoke-Native {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,
        [string[]]$Arguments = @(),
        [switch]$Silent,
        [switch]$IgnoreExitCode
    )
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        if ($Silent) {
            & $FilePath @Arguments *> $null
        } else {
            & $FilePath @Arguments
        }
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevEap
    }
    if (-not $IgnoreExitCode -and $code -ne 0) {
        throw "Lệnh thất bại (exit code $code): $FilePath $($Arguments -join ' ')"
    }
}

function Invoke-DockerDown([string]$ComposeFile = "docker-compose.yml", [string]$Project = "") {
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $composeArgs = @("compose")
        if ($Project) { $composeArgs += @("-p", $Project) }
        $composeArgs += @("-f", $ComposeFile, "down", "--remove-orphans")
        if ($Rehearsal) {
            & docker @composeArgs *> $null
        } else {
            & docker @composeArgs -v *> $null
        }
    } catch {
        # Bỏ qua nếu stack chưa chạy
    } finally {
        $ErrorActionPreference = $prevEap
    }
}

function Assert-DockerReady {
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $ver = & docker info --format "{{.ServerVersion}}" 2>$null
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevEap
    }
    if ($code -ne 0 -or [string]::IsNullOrWhiteSpace("$ver")) {
        throw "Docker Desktop Linux Engine chưa sẵn sàng hoặc đang tạm dừng (exit code $code). Hãy chạy 'docker desktop restart' hoặc mở Docker Desktop trước khi chạy demo."
    }
}

function Assert-PortsFree([int[]]$Ports) {
    $busy = @()
    foreach ($p in $Ports) {
        $conn = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($conn) {
            $proc = Get-Process -Id $conn.OwningProcess -ErrorAction SilentlyContinue
            $procName = if ($proc) { $proc.ProcessName } else { "Unknown" }
            $busy += "Port $p đang bị chiếm bởi tiến trình '$procName' (PID $($conn.OwningProcess))"
        }
    }
    if ($busy.Count -gt 0) {
        Write-Host ""
        Write-Host "CẢNH BÁO XUNG ĐỘT CỔNG TRÊN WINDOWS:" -ForegroundColor Red
        foreach ($b in $busy) {
            Write-Host "  - $b" -ForegroundColor Yellow
        }
        Write-Host "  -> Kiểm tra ứng dụng đang dùng các cổng trên và dừng ứng dụng đó nếu phù hợp." -ForegroundColor Cyan
        if (-not $Rehearsal) {
            Write-Host "     Nếu chỉ cổng 3306 bị chiếm, dùng -Rehearsal để chuyển MySQL demo sang 23306." -ForegroundColor White
        }
        throw "Không thể khởi động Docker container vì cổng đang bị chiếm dụng."
    }
}

function Stop-AllTopicsEnvironment([switch]$CleanRehearsal) {
    Assert-DockerReady
    if ($Rehearsal -and -not $CleanRehearsal) {
        Write-Step "Diễn tập với project riêng $env:COMPOSE_PROJECT_NAME; giữ các volume hiện có."
        return
    }
    if ($Rehearsal) {
        Write-Step "Dừng các project diễn tập; giữ volume và các project khác."
    } else {
        Write-Step "Đang dọn dẹp toàn bộ Docker containers & volumes của các Topics để cô lập môi trường..."
    }

    $composeTargets = @(
        @{ Dir = $Topic1Dir; File = "docker-compose.yml"; Project = "dbms-rehearsal-topic1" },
        @{ Dir = $Topic2Dir; File = "benchmark\docker-compose.yml"; Project = "dbms-rehearsal-topic2" },
        @{ Dir = $Topic3Dir; File = "docker-compose.yml"; Project = "dbms-rehearsal-topic3" },
        @{ Dir = $Topic4Dir; File = "docker-compose.yml"; Project = "dbms-rehearsal-topic4" },
        @{ Dir = $Topic5Dir; File = "docker-compose.yml"; Project = "dbms-rehearsal-topic5" },
        @{ Dir = $Topic5Dir; File = "docker-compose.b2.yml"; Project = "dbms-rehearsal-topic5-b2" }
    )

    foreach ($t in $composeTargets) {
        $composePath = Join-Path $t.Dir $t.File
        if (Test-Path -LiteralPath $composePath) {
            Push-Location $t.Dir
            try {
                if ($Rehearsal) {
                    Invoke-DockerDown -ComposeFile $t.File -Project $t.Project
                } else {
                    Invoke-DockerDown -ComposeFile $t.File
                }
            } finally {
                Pop-Location
            }
        }
    }

    if ($Rehearsal) { return }

    # Xóa các container đặt container_name cố định (trường hợp từng tạo từ thư mục/project khác)
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & docker rm -f -v bench_mysql bench_mongo tx-mysql tx-lab *> $null
    } finally {
        $ErrorActionPreference = $prevEap
    }

    Write-Host "    -> Đã giải phóng sạch containers, volumes và ports (3306, 3307, 13306, 27017-27019)." -ForegroundColor DarkGray
}

function Ensure-Venv([string]$WorkDir, [string]$VenvRelPath, [string[]]$Packages, [string]$ReqFile = "") {
    $venvPython = Join-Path $WorkDir "$VenvRelPath\Scripts\python.exe"
    $marker = Join-Path $WorkDir "$VenvRelPath\.demo-dependencies"
    $signature = $Packages -join "`n"
    if ($ReqFile) {
        $requirements = Join-Path $WorkDir $ReqFile
        if (-not (Test-Path -LiteralPath $requirements)) { throw "Thiếu file thư viện: $requirements" }
        $signature += "`nrequirements:" + (Get-FileHash -LiteralPath $requirements -Algorithm SHA256).Hash
    }
    $newVenv = -not (Test-Path -LiteralPath $venvPython)
    if ($newVenv) {
        Write-Step "Khởi tạo môi trường Python ảo tại $WorkDir\$VenvRelPath..."
        Invoke-Native -FilePath "python" -Arguments @("-m", "venv", (Join-Path $WorkDir $VenvRelPath)) | Out-Host
    }
    if ($newVenv -or -not (Test-Path -LiteralPath $marker) -or [IO.File]::ReadAllText($marker) -cne $signature) {
        # Chỉ đánh dấu sẵn sàng sau khi cài thành công; lần cài bị ngắt có thể chạy tiếp.
        Push-Location $WorkDir
        try {
            if ($ReqFile) {
                Invoke-Native -FilePath $venvPython -Arguments @("-m", "pip", "install", "-r", $ReqFile) | Out-Host
            }
            if ($Packages.Count -gt 0) {
                Invoke-Native -FilePath $venvPython -Arguments (@("-m", "pip", "install") + $Packages) | Out-Host
            }
            Invoke-Native -FilePath $venvPython -Arguments @("-m", "pip", "check") | Out-Host
            [IO.File]::WriteAllText($marker, $signature)
        } finally {
            Pop-Location
        }
    }
    return [string]$venvPython
}

function Get-TopicPython([int]$Number) {
    switch ($Number) {
        1 { Ensure-Venv -WorkDir $Topic1Dir -VenvRelPath ".venv" -ReqFile "requirements.txt" -Packages @() }
        2 { Ensure-Venv -WorkDir $Topic2Dir -VenvRelPath "benchmark\.venv" -ReqFile "benchmark\requirements.txt" -Packages @() }
        3 { Ensure-Venv -WorkDir $Topic3Dir -VenvRelPath ".venv" -ReqFile "benchmark\requirements.txt" -Packages @() }
        5 { Ensure-Venv -WorkDir $Topic5Dir -VenvRelPath ".venv" -Packages @(
            "PyMySQL[rsa]==1.2.3", "pymongo==4.19.0", "PyYAML==6.0.3", "tzdata==2026.5"
        ) }
    }
}

function Ensure-Topic5Config([string]$Python) {
    $hasEnv = Test-Path -LiteralPath '.env'
    $hasConfig = Test-Path -LiteralPath 'experiments\concurrency_control\config\config.yaml'
    if ($hasEnv -xor $hasConfig) {
        throw 'Topic 5: thiếu một trong hai file .env/config.yaml. Khôi phục cặp cấu hình đã dùng với volume hiện có trước khi chạy lại.'
    }
    if (-not $hasEnv) {
        Invoke-Native -FilePath $Python -Arguments @("-X", "utf8", "experiments/concurrency_control/run.py", "init-config")
    }
}

function Invoke-Prepare {
    Assert-DockerReady
    Write-Header "CHUẨN BỊ TRƯỚC BUỔI DEMO (không chạy thí nghiệm)"
    Invoke-Native -FilePath "python" -Arguments @("-c", "import sys; assert sys.version_info >= (3,11), 'Can Python 3.11 tro len'")
    foreach ($number in @(1, 2, 3, 5)) { $null = Get-TopicPython $number }
    Push-Location $Topic2Dir
    try {
        Invoke-Native -FilePath (Get-TopicPython 2) -Arguments @('-X', 'utf8', 'benchmark/bench.py', 'init')
    } finally { Pop-Location }
    Push-Location $Topic5Dir
    try { Ensure-Topic5Config -Python (Get-TopicPython 5) } finally { Pop-Location }
    $targets = @(
        @{ Dir = $Topic1Dir; File = 'docker-compose.yml' },
        @{ Dir = (Join-Path $Topic2Dir 'benchmark'); File = 'docker-compose.yml' },
        @{ Dir = $Topic3Dir; File = 'docker-compose.yml' },
        @{ Dir = $Topic5Dir; File = 'docker-compose.yml' },
        @{ Dir = $Topic5Dir; File = 'docker-compose.b2.yml' }
    )
    foreach ($target in $targets) {
        Push-Location $target.Dir
        try {
            Write-Step "Tải image: $($target.Dir)"
            Invoke-Native -FilePath 'docker' -Arguments @('compose', '-f', $target.File, 'pull')
        } finally { Pop-Location }
    }
    Push-Location $Topic4Dir
    try {
        if ($Rehearsal) { $env:COMPOSE_PROJECT_NAME = 'dbms-rehearsal-topic4' }
        Write-Step 'Build image Topic 4 (lần đầu cần Internet)...'
        Invoke-Native -FilePath 'docker' -Arguments @('compose', 'build')
    } finally { Pop-Location }
    Write-Step 'Đã chuẩn bị thư viện, cấu hình và image. Chạy run_demo.ps1 để mở menu demo.'
}

# ==============================================================================
# TOPIC 1: DATA STORAGE & MANAGEMENT
# ==============================================================================
function Invoke-Topic1 {
    if ($Rehearsal) { $env:COMPOSE_PROJECT_NAME = 'dbms-rehearsal-topic1' }
    if ($Rehearsal) { $env:TOPIC_MYSQL_PORT = '23306' }
    Write-Header "TOPIC 1: DATA STORAGE & MANAGEMENT (MySQL InnoDB vs MongoDB WiredTiger)"
    Stop-AllTopicsEnvironment
    Assert-PortsFree @([int]$(if ($Rehearsal) {23306} else {3306}), 27017)

    $py = Get-TopicPython 1

    Push-Location $Topic1Dir
    try {
        Write-Step "1. Khởi động MySQL 8.0 và MongoDB 7.0 (docker compose up -d)..."
        Invoke-Native -FilePath "docker" -Arguments @("compose", "up", "-d")

        Write-Step "2. Đợi Database sẵn sàng..."
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "-c", "import main; main.wait_for_databases()")

        Write-Step "3. Chạy Kịch bản B (Bảng 3.2: Dung lượng logic, đĩa và secondary index trên 10.000 đơn hàng)..."
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "scenario_b.py")

        if ($FullBenchmark) {
            Write-Step "4. Chạy Kịch bản C (Bảng 3.3: 1 warm-up + 5 lượt đo Bulk INSERT, UPDATE, DELETE & OPTIMIZE/compact)..."
            Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "scenario_c.py")
        } else {
            Write-Step "4. Chạy Kịch bản C (Chế độ Demo 1 lượt: Bulk INSERT, UPDATE, DELETE, Data_free/Reusable & OPTIMIZE/compact)..."
            Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "-c", "import scenario_c; scenario_c.run_scenario()")
        }
    } finally {
        Write-Step "5. Dọn dẹp môi trường Topic 1..."
        Invoke-DockerDown -ComposeFile "docker-compose.yml"
        Pop-Location
    }
}

# ==============================================================================
# TOPIC 2: INDEXING
# ==============================================================================
function Invoke-Topic2Step([string]$StepName) {
    $global:LASTEXITCODE = 0
    & .\benchmark\live_demo.ps1 $StepName
    if ($LASTEXITCODE -ne 0) {
        throw "Topic 2 thất bại tại bước '$StepName' (exit code $LASTEXITCODE)"
    }
}

function Invoke-Topic2 {
    if ($Rehearsal) { $env:COMPOSE_PROJECT_NAME = 'dbms-rehearsal-topic2' }
    Write-Header "TOPIC 2: INDEXING (100.000 Products - Access Path, Sort, Covering & Array Index)"
    Stop-AllTopicsEnvironment
    Assert-PortsFree @(13306, 27018)

    $py = Get-TopicPython 2

    Push-Location $Topic2Dir
    try {
        if ($FullBenchmark) {
            Write-Step "Chạy protocol đầy đủ E1-E7 và E5b/E6b (benchmark/bench.py full)..."
            Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "benchmark/bench.py", "full")
            return
        }

        Write-Step "1. Khởi động container (cổng 13306, 27018) và nạp 100.000 sản phẩm (live_demo.ps1 prepare)..."
        Invoke-Topic2Step "prepare"
        Invoke-Topic2Step "doctor"

        Write-Step "2. Hiển thị cấu trúc Dataset mẫu (MySQL JSON column vs MongoDB BSON array)..."
        Invoke-Topic2Step "dataset"

        Write-Step "3. Thực nghiệm E1: Tìm một SKU (ALL -> ref | COLLSCAN -> IXSCAN)..."
        Invoke-Topic2Step "1"

        Write-Step "4. Thực nghiệm E3: Thứ tự cột trong Index ghép + LIMIT 50 (Loại bỏ bước SORT)..."
        Invoke-Topic2Step "3"

        Write-Step "5. Thực nghiệm E4 (Trọng tâm chính văn): Covering Index (Using index | PROJECTION_COVERED, docsExamined=0)..."
        Invoke-Topic2Step "4"

        Write-Step "6. Thực nghiệm E7: Index trên mảng tags='gaming' (Multi-Valued Index vs Multikey Index)..."
        Invoke-Topic2Step "7"
    } finally {
        Write-Step "7. Dọn dẹp môi trường Topic 2..."
        Invoke-DockerDown -ComposeFile "benchmark\docker-compose.yml"
        Pop-Location
    }
}

# ==============================================================================
# TOPIC 3: QUERY PROCESSING
# ==============================================================================
function Invoke-Topic3 {
    if ($Rehearsal) { $env:COMPOSE_PROJECT_NAME = 'dbms-rehearsal-topic3' }
    if ($Rehearsal) { $env:TOPIC_MYSQL_PORT = '23306' }
    Write-Header "TOPIC 3: QUERY PROCESSING (Filter, JOIN / `$lookup, Aggregation, Customer Filter)"
    Stop-AllTopicsEnvironment
    Assert-PortsFree @([int]$(if ($Rehearsal) {23306} else {3306}), 27017)

    $py = Get-TopicPython 3

    Push-Location $Topic3Dir
    try {
        Write-Step "1. Khởi động MySQL 8.4 và MongoDB 8.0 (docker compose up -d --wait)..."
        Invoke-Native -FilePath "docker" -Arguments @("compose", "up", "-d", "--wait")

        Write-Step "2. Nạp bộ dữ liệu thương mại điện tử (1.000 KH, 500 SP, 10.000 đơn hàng)..."
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "benchmark/setup.py", "--orders", "10000")

        $runs = if ($FullBenchmark) { "30" } else { "5" }
        $warmups = if ($FullBenchmark) { "5" } else { "1" }

        Write-Step "3. Đo Pha 1 - Baseline (Chưa có index customer_id trên MongoDB, runs=$runs, warmups=$warmups)..."
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "benchmark/run.py", "--phase", "baseline", "--runs", $runs, "--warmups", $warmups, "--out", "runs/demo_initial.csv", "--plans", "runs/demo_plans_initial.json")

        Write-Step "4. Bổ sung 2 chỉ mục customer_id trên MongoDB (customers & orders)..."
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "benchmark/indexes.py")

        Write-Step "5. Đo Pha 2 - Indexed (Sau khi tối ưu index cho `$lookup và filter, runs=$runs, warmups=$warmups)..."
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "benchmark/run.py", "--phase", "indexed", "--runs", $runs, "--warmups", $warmups, "--out", "runs/demo_indexed.csv", "--plans", "runs/demo_plans_indexed.json")
    } finally {
        Write-Step "6. Dọn dẹp môi trường Topic 3..."
        Invoke-DockerDown -ComposeFile "docker-compose.yml"
        Pop-Location
    }
}

# ==============================================================================
# TOPIC 4: TRANSACTION
# ==============================================================================
function Invoke-Topic4 {
    if ($Rehearsal) { $env:COMPOSE_PROJECT_NAME = 'dbms-rehearsal-topic4' }
    if ($Rehearsal) { $env:MYSQL_HOST_PORT = '23306' }
    Write-Header "TOPIC 4: TRANSACTION (ACID, Isolation Anomalies, Recovery & Concurrency Throughput)"
    Stop-AllTopicsEnvironment
    Assert-PortsFree @([int]$(if ($Rehearsal) {23306} else {3306}), 27017, 27018, 27019)

    Push-Location $Topic4Dir
    try {
        Write-Step "1. Khởi động tx-mysql (8.4.2) và tx-lab (MongoDB 8.0.23 Replica Set 3 node + Python test runner)..."
        Invoke-Native -FilePath "docker" -Arguments @("compose", "up", "-d")

        Write-Step "2. Đợi tx-mysql và tx-lab đạt trạng thái healthy..."
        $maxWait = 90
        $ready = $false
        for ($i = 0; $i -lt $maxWait; $i++) {
            $prevEap = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            $rawLines = & docker compose ps --format json 2>$null
            $psExit = $LASTEXITCODE
            $ErrorActionPreference = $prevEap

            if ($psExit -eq 0 -and $rawLines) {
                $joined = ($rawLines -join "`n").Trim()
                $status = @()
                if ($joined.StartsWith("[")) {
                    $parsed = $joined | ConvertFrom-Json
                    if ($parsed) { $status = @($parsed) }
                } else {
                    $status = @($rawLines | Where-Object { $_ -and $_.Trim() -ne "" } | ForEach-Object { $_ | ConvertFrom-Json })
                }
                if ($status.Count -ge 2) {
                    $allHealthy = $true
                    foreach ($s in $status) {
                        if ($s.Health -ne "healthy") { $allHealthy = $false }
                    }
                    if ($allHealthy) {
                        $ready = $true
                        break
                    }
                }
            }
            Start-Sleep -Seconds 2
        }
        if (-not $ready) {
            Invoke-Native -FilePath "docker" -Arguments @("compose", "ps") -IgnoreExitCode
            throw "Topic 4: tx-mysql và tx-lab không đạt trạng thái healthy sau $($maxWait * 2) giây."
        }

        $execBaseArgs = @(
            "compose", "exec", "-T",
            "-e", "MYSQL_PWD=root",
            "-e", "MYSQL_CLI=mysql -h mysql -P 3306 -u root --default-character-set=utf8mb4",
            "lab", "python", "run.py"
        )

        if ($FullBenchmark) {
            Write-Step "3. Chạy toàn bộ 24 bài test Kịch bản A, B, C (bao gồm C1 kill -9 crash recovery)..."
            Invoke-Native -FilePath "docker" -Arguments ($execBaseArgs + @("--allow-crash"))
        } else {
            Write-Step "3. Chạy gói Demo (Toàn bộ 18 test Kịch bản A & B + C2/C3 3 lần lặp xoay vòng chống nhiễu)..."
            Invoke-Native -FilePath "docker" -Arguments ($execBaseArgs + @("--reps", "3", "--orders", "150", "--warmup", "40", "--threads", "4", "--per-thread", "40"))
        }

        if (Test-Path -LiteralPath "results\latest\summary.md") {
            Write-Step "4. Tóm tắt kết quả kiểm chứng (results/latest/summary.md):"
            Get-Content "results\latest\summary.md" | Select-Object -First 45
        }
    } finally {
        Write-Step "5. Dọn dẹp môi trường Topic 4..."
        Invoke-DockerDown -ComposeFile "docker-compose.yml"
        Pop-Location
    }
}

# ==============================================================================
# TOPIC 5: CONCURRENCY CONTROL
# ==============================================================================
function Invoke-Topic5 {
    if ($Rehearsal) { $env:COMPOSE_PROJECT_NAME = 'dbms-rehearsal-topic5' }
    $b2Project = if ($Rehearsal) { 'dbms-rehearsal-topic5-b2' } else { 'dbms-b2' }
    Write-Header "TOPIC 5: CONCURRENCY CONTROL (Last Item, Lock Wait/Deadlock vs WriteConflict, Throughput)"
    Stop-AllTopicsEnvironment
    Assert-PortsFree @(3307, 27018, 27019)

    $py = Get-TopicPython 5

    Push-Location $Topic5Dir
    try {
        Write-Step "1. Chuẩn bị cặp .env/config.yaml (giữ cấu hình để khớp mật khẩu volume)..."
        Ensure-Topic5Config -Python $py

        Write-Step "2. Khởi động MySQL (3307) & MongoDB Standalone (27018) cho E1 và E3..."
        Invoke-Native -FilePath "docker" -Arguments @("compose", "up", "-d", "--wait", "--wait-timeout", "240")

        Write-Step "3. Khởi động MongoDB Replica Set rsB2 (27019) cho E2..."
        Invoke-Native -FilePath "docker" -Arguments @("compose", "-p", $b2Project, "-f", "docker-compose.b2.yml", "up", "-d", "--wait", "--wait-timeout", "240", "mongodb")
        Invoke-Native -FilePath "docker" -Arguments @("compose", "-p", $b2Project, "-f", "docker-compose.b2.yml", "exec", "-T", "mongodb", "mongosh", "--quiet", "--host", "127.0.0.1", "--file", "/opt/b2/setup-mongodb.js")

        Write-Step "4. Kiểm tra kết nối và dữ liệu khởi tạo (check --db both)..."
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "experiments/concurrency_control/run.py", "check", "--db", "both")

        Write-Step "5. Chạy E1 (safe): 2 worker cùng tranh mua sản phẩm cuối (stock=1 -> 0, 20 lượt)..."
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "experiments/concurrency_control/run.py", "safe", "--db", "both", "--repetitions", "20", "--save")

        Write-Step "6. Chạy E2.1 (wait): 2 giao dịch cùng sửa 1 sản phẩm (MySQL chờ khóa -> (8,10) vs MongoDB WriteConflict 112 -> (9,10))..."
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "experiments/concurrency_control/run.py", "b2", "--db", "mysql", "--variant", "wait", "--repetitions", "3", "--save")
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "experiments/concurrency_control/run.py", "b2", "--db", "mongodb", "--variant", "wait", "--repetitions", "3", "--save")

        Write-Step "7. Chạy E2.2 (detect): 2 giao dịch cập nhật chéo 1->2 và 2->1 (MySQL Deadlock 1213 vs MongoDB WriteConflict 112 -> (9,9))..."
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "experiments/concurrency_control/run.py", "b2", "--db", "mysql", "--variant", "detect", "--repetitions", "3", "--save")
        Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "experiments/concurrency_control/run.py", "b2", "--db", "mongodb", "--variant", "detect", "--repetitions", "3", "--save")

        if ($FullBenchmark) {
            Write-Step "8. Chạy E3 (benchmark đầy đủ như báo cáo: workers 1 10 50 100, 1000 ops)..."
            Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "experiments/concurrency_control/run.py", "benchmark", "--db", "both", "--workload", "both", "--workers", "1", "10", "50", "100", "--total-operations", "1000", "--warmup", "100", "--repetitions", "1", "--save")
        } else {
            Write-Step "8. Chạy E3 (benchmark nhanh cho buổi Demo: workers 1 50, 300 ops trên cả Hotspot & Distributed)..."
            Invoke-Native -FilePath $py -Arguments @("-X", "utf8", "experiments/concurrency_control/run.py", "benchmark", "--db", "both", "--workload", "both", "--workers", "1", "50", "--total-operations", "300", "--warmup", "30", "--repetitions", "1", "--save")
        }
    } finally {
        Write-Step "9. Dọn dẹp môi trường Topic 5..."
        Invoke-DockerDown -ComposeFile "docker-compose.yml"
        Invoke-DockerDown -ComposeFile "docker-compose.b2.yml" -Project $b2Project
        Pop-Location
    }
}

# ==============================================================================
# ĐIỀU PHỐI MENU & THỰC THI
# ==============================================================================
function Invoke-TimedTopic([string]$Number) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    try {
        switch ($Number) {
            "1" { Invoke-Topic1 }
            "2" { Invoke-Topic2 }
            "3" { Invoke-Topic3 }
            "4" { Invoke-Topic4 }
            "5" { Invoke-Topic5 }
        }
    } finally {
        Write-Step ("Topic {0}: tổng thời gian {1:N1} giây (gồm chuẩn bị và dọn container)." -f $Number, $clock.Elapsed.TotalSeconds)
    }
}

function Run-Selection([string]$Choice) {
    switch ($Choice) {
        "1"     { Invoke-TimedTopic "1" }
        "2"     { Invoke-TimedTopic "2" }
        "3"     { Invoke-TimedTopic "3" }
        "4"     { Invoke-TimedTopic "4" }
        "5"     { Invoke-TimedTopic "5" }
        "all"   {
            foreach ($number in 1..5) { Invoke-TimedTopic "$number" }
            Write-Header "HOÀN TẤT TOÀN BỘ 5 TOPICS DEMO!"
        }
        "prepare" { Invoke-Prepare }
        "clean" { Stop-AllTopicsEnvironment -CleanRehearsal }
    }
}

$previousDemoEnvironment = @{}
foreach ($name in @('COMPOSE_PROJECT_NAME', 'TOPIC_MYSQL_PORT', 'MYSQL_HOST_PORT')) {
    $previousDemoEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

try {
    if ($Topic -ne "menu") {
        Run-Selection $Topic
        exit 0
    }

    while ($true) {
        Write-Header "MENU DEMO THỰC NGHIỆM CO3021 (MySQL InnoDB vs MongoDB WiredTiger)"
        $modeLabel = if ($FullBenchmark) { "FULL BENCHMARK (Số vòng lặp đầy đủ như báo cáo)" } else { "FAST LIVE DEMO (Tối ưu thời gian thuyết trình)" }
        Write-Host "  Chế độ hiện tại : $modeLabel" -ForegroundColor Magenta
        if ($Rehearsal) {
            Write-Host "  Diễn tập       : Project riêng; giữ volume; MySQL Topics 1/3/4 ở cổng 23306" -ForegroundColor DarkCyan
        } else {
            Write-Host "  Cô lập dữ liệu  : Tự động 'docker compose down -v' trước & sau mỗi Topic" -ForegroundColor DarkCyan
        }
        Write-Host ""
        Write-Host "  [1] Topic 1 - Data Storage & Management (Kịch bản B & C: Dung lượng, Nén, Ghi & OPTIMIZE/compact)"
        Write-Host "  [2] Topic 2 - Indexing (Live Demo E1, E3, E4 Covering Index, E7 Array Index trên 100.000 SP)"
        Write-Host "  [3] Topic 3 - Query Processing (4 truy vấn trước & sau khi tối ưu Index `$lookup cho MongoDB)"
        Write-Host "  [4] Topic 4 - Transaction (Kịch bản A Atomicity, B Isolation/Write Skew, C2/C3 Throughput)"
        Write-Host "  [5] Topic 5 - Concurrency Control (E1 Last Item, E2.1 Lock Wait, E2.2 Deadlock vs WriteConflict, E3)"
        Write-Host "  [A] Chạy LIÊN TỤC & LẦN LƯỢT cả 5 Topics (1 -> 2 -> 3 -> 4 -> 5)"
        if ($Rehearsal) {
            Write-Host "  [C] Dừng container diễn tập của cả 5 Topics (giữ volume)"
        } else {
            Write-Host "  [C] Dọn sạch toàn bộ Docker containers & volumes của cả 5 Topics"
        }
        Write-Host "  [P] Chuẩn bị thư viện và image trước buổi demo (không chạy thí nghiệm)"
        Write-Host "  [F] Chuyển đổi chế độ Fast Demo <-> Full Benchmark"
        Write-Host "  [Q] Thoát"
        Write-Host ""

        $inputChoice = (Read-Host "Chọn chức năng (1-5, A, P, C, F, Q) hoặc nhập chuỗi thứ tự (vd: 1,4,5)").Trim().ToLower()

        if ($inputChoice -eq "q") {
            Write-Host "Đã thoát chương trình Demo." -ForegroundColor Yellow
            break
        } elseif ($inputChoice -eq "f") {
            $FullBenchmark = -not $FullBenchmark
            continue
        } elseif ($inputChoice -eq "p") {
            Run-Selection "prepare"
        } elseif ($inputChoice -eq "a") {
            Run-Selection "all"
        } elseif ($inputChoice -eq "c") {
            Run-Selection "clean"
        } elseif ($inputChoice -match "^[1-5](,[1-5])*$") {
            $seq = $inputChoice.Split(",")
            foreach ($item in $seq) {
                Run-Selection $item.Trim()
            }
        } else {
            Write-Host "Lựa chọn không hợp lệ. Vui lòng nhập 1..5, chuỗi thứ tự (vd: 1,3,4), A, P, C, F hoặc Q." -ForegroundColor Red
        }
    }
} finally {
    foreach ($name in $previousDemoEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previousDemoEnvironment[$name], 'Process')
    }
}
