$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$uvVersion = '0.13.12'
$uvUrl = "https://github.com/astral-sh/uv/releases/download/$uvVersion/uv-x86_64-pc-windows-msvc.zip"
$uvHash = '12c4aa5774d2924cbc8b9b7a6b351951f9dfc5d7f11995742ed558434114bd1d'
$uvExeHash = 'e7dda63e9ff3a853ccc9fab500cd76ee5d1d9b33565ffc51f0d29561c23e3be3'
$pythonRequest = 'cpython-3.12.16-windows-x86_64'
$pythonUrl = 'https://releases.astral.sh/github/python-build-standalone/releases/download/20261201/cpython-3.12.16%2B20261201-x86_64-pc-windows-msvc-install_only_stripped.tar.gz'
$machine = $env:PROCESSOR_ARCHITEW6432
if (!$machine) { $machine = $env:PROCESSOR_ARCHITECTURE }
if ($machine -ne 'AMD64' -or [Environment]::OSVersion.Version.Major -lt 10) {
    Write-Host 'Windows 10 이상 x64 환경에서 실행해 주세요.'
    exit 1
}

Set-Location -LiteralPath $PSScriptRoot
$data = Join-Path $PSScriptRoot 'data'
$local = Join-Path $PSScriptRoot '.runtime'
$uv = Join-Path $local 'uv.exe'
$python = Join-Path $local 'venv\Scripts\python.exe'
$marker = Join-Path $local 'installed.txt'
$log = Join-Path $data 'bootstrap.log'
$lock = $null

function Test-Environment {
    $ErrorActionPreference = 'Continue'
    if (!(Test-Path -LiteralPath $python -PathType Leaf) -or
        !(Test-Path -LiteralPath $uv -PathType Leaf)) { return $false }
    if ((Get-FileHash -LiteralPath $uv).Hash -ne $uvExeHash) { return $false }
    & $python -I -B -X utf8 -c "import sys, struct, sqlite3, streamlit, pandas, numpy, scipy, networkx, plotly, sklearn, umap, threadpoolctl; assert sys.version_info[:3] == (3,12,16) and struct.calcsize('P') == 8" 2>&1 | ForEach-Object { "$_" } | Out-File -LiteralPath $log -Encoding UTF8 -Append
    if ($LASTEXITCODE -ne 0) { return $false }
    & $uv --no-config --offline pip check --python $python 2>&1 | ForEach-Object { "$_" } | Out-File -LiteralPath $log -Encoding UTF8 -Append
    return ($LASTEXITCODE -eq 0)
}

function Invoke-Uv {
    $ErrorActionPreference = 'Continue'
    & $uv --no-config @args 2>&1 | ForEach-Object { "$_" } | Out-File -LiteralPath $log -Encoding UTF8 -Append
    if ($LASTEXITCODE -ne 0) { throw "uv 작업 실패 (종료 코드 $LASTEXITCODE)" }
}

function Test-LauncherActive {
    $stream = $null
    try {
        $stream = [IO.File]::Open((Join-Path $data 'launcher.lock'), 'Open', 'ReadWrite', 'ReadWrite')
        $stream.Lock(0, 1)
        return $false
    } catch [IO.FileNotFoundException] {
        return $false
    } catch [IO.IOException] {
        if (($_.Exception.HResult -band 0xffff) -ne 33) { throw }
        return $true
    } finally {
        if ($stream) { $stream.Dispose() }
    }
}

try {
    Import-Module (Join-Path $PSHOME 'Modules/Microsoft.PowerShell.Utility/Microsoft.PowerShell.Utility.psd1')
    Import-Module (Join-Path $PSHOME 'Modules/Microsoft.PowerShell.Archive/Microsoft.PowerShell.Archive.psd1')
    if (!(Test-Path -LiteralPath 'launch.py' -PathType Leaf)) {
        throw 'ZIP 파일 전체를 쓰기 가능한 로컬 폴더에 압축 해제해 주세요.'
    }
    [void][IO.Directory]::CreateDirectory($data)
    try {
        $lock = [IO.File]::Open((Join-Path $data 'bootstrap.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    } catch [IO.IOException] {
        if (($_.Exception.HResult -band 0xffff) -ne 32) { throw }
        if ((Test-LauncherActive) -and (Test-Path -LiteralPath $python -PathType Leaf)) {
            & $python -I -B -X utf8 'launch.py' --reconnect
            if ($LASTEXITCODE -ne 3) { exit $LASTEXITCODE }
        }
        Write-Host '이 폴더에서 Trope Atlas를 설치하거나 시작하고 있습니다. 잠시 후 다시 실행하세요.'
        exit 1
    }

    # The launcher can still own its lock if the previous bootstrap was interrupted.
    if ((Test-LauncherActive) -and (Test-Path -LiteralPath $python -PathType Leaf)) {
        & $python -I -B -X utf8 'launch.py' --reconnect
        if ($LASTEXITCODE -ne 3) { exit $LASTEXITCODE }
    }

    # Keep uv configuration and the managed interpreter scoped to this process and folder.
    Get-ChildItem Env:UV_* | ForEach-Object { Remove-Item -LiteralPath "Env:$($_.Name)" }
    Remove-Item Env:VIRTUAL_ENV -ErrorAction SilentlyContinue
    $env:UV_PROJECT_ENVIRONMENT = Join-Path $local 'venv'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $local 'python'
    $env:UV_CACHE_DIR = Join-Path $local 'cache'
    $env:UV_NO_ENV_FILE = '1'
    $env:UV_NO_PROGRESS = '1'
    $env:NUMBA_CACHE_DIR = Join-Path $data 'numba-cache'

    $fingerprint = @($uvVersion, $uvHash, $pythonUrl, (Get-FileHash -LiteralPath 'uv.lock').Hash,
        (Get-FileHash -LiteralPath 'pyproject.toml').Hash, $PSScriptRoot) -join '|'
    $ready = (Test-Path -LiteralPath $marker -PathType Leaf) -and
        ([IO.File]::ReadAllText($marker) -eq $fingerprint) -and (Test-Environment)

    if (!$ready) {
        Write-Host @'
Trope Atlas

트로프 조합으로 발견하는 새로운 캐릭터 유형

[최초 실행 안내]

프로그램 실행에 필요한 환경이 아직 준비되지 않았습니다.

다음 구성 요소를 공식 배포 출처에서 다운로드합니다.

- Python 실행 환경
- 패키지 관리 도구 uv
- Trope Atlas 실행에 필요한 라이브러리

최초 설치에는 인터넷 연결과 저장 공간이 필요합니다.
관리자 권한은 필요하지 않습니다.

설치가 완료되면 이후에는 인터넷 연결 없이 동봉된 가상 데이터로 프로그램을 사용할 수 있습니다.
'@
        if (Test-Path -LiteralPath $local) {
            Write-Host '이전 설치가 완료되지 않았거나 실행 환경을 다시 설치해야 합니다.'
        }
        if ((Read-Host '설치를 진행하시겠습니까? (Y/N)') -ne 'Y') {
            Write-Host '설치를 취소했습니다.'
            exit 0
        }

        $free = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($local)).AvailableFreeSpace
        if ($free -lt 2GB) { throw '설치하려면 2 GB 이상의 여유 공간을 확보해 주세요.' }
        [void][IO.Directory]::CreateDirectory($local)
        if (Test-Path -LiteralPath $marker) { Remove-Item -LiteralPath $marker }
        @("uv $uvVersion $uvUrl", "uv SHA-256 $uvHash", "Python $pythonUrl") |
            Set-Content -LiteralPath $log -Encoding UTF8

        Write-Host '공식 배포 출처에서 uv를 다운로드합니다.'
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $archive = Join-Path $local 'uv.zip'
        Invoke-WebRequest -UseBasicParsing -Uri $uvUrl -OutFile $archive -TimeoutSec 90
        if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $uvHash) {
            throw 'uv 다운로드 파일의 SHA-256 검증에 실패했습니다.'
        }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $zip = [IO.Compression.ZipFile]::OpenRead($archive)
        try {
            [IO.Compression.ZipFileExtensions]::ExtractToFile($zip.GetEntry('uv.exe'), $uv, $true)
        } finally {
            $zip.Dispose()
        }
        if ((Get-FileHash -LiteralPath $uv).Hash -ne $uvExeHash) {
            throw '압축을 푼 uv 실행 파일의 SHA-256 검증에 실패했습니다.'
        }
        Remove-Item -LiteralPath $archive
        Write-Host 'Python과 잠금 파일에 명시된 실행 라이브러리를 설치합니다.'
        Invoke-Uv python install $pythonRequest --no-bin --no-registry --reinstall
        Invoke-Uv venv --managed-python --no-python-downloads --python $pythonRequest --clear $env:UV_PROJECT_ENVIRONMENT
        Invoke-Uv sync --locked --no-default-groups --no-install-project --no-build --link-mode copy --managed-python --no-python-downloads --python $pythonRequest
        if (!(Test-Environment)) { throw '설치한 실행 환경의 정상 동작을 확인하지 못했습니다.' }
        [IO.File]::WriteAllText($marker, $fingerprint)
    }

    & $python -I -B -X utf8 'launch.py'
    exit $LASTEXITCODE
} catch {
    $detail = $_.Exception.Message
    try { Add-Content -LiteralPath $log -Value $detail -Encoding UTF8 } catch {}
    Write-Host "Trope Atlas 설치 또는 실행 오류: $detail"
    Write-Host '인터넷 연결, 디스크 여유 공간 및 폴더 쓰기 권한을 확인한 뒤 다시 실행해 주세요.'
    Write-Host "설치 기록: $log"
    exit 1
} finally {
    if ($lock) { $lock.Dispose() }
}
