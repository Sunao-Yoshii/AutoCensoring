function Get-AutoCensoringGit {
    param([Parameter(Mandatory = $true)][string]$ApplicationRoot)

    $installedGit = Get-Command git.exe -ErrorAction SilentlyContinue
    if ($null -ne $installedGit) {
        Write-Host "既存のGitを使用します: $($installedGit.Source)"
        return $installedGit.Source
    }

    $portableGitRoot = Join-Path $ApplicationRoot '.runtime\git'
    $portableGit = Join-Path $portableGitRoot 'cmd\git.exe'
    if (Test-Path -LiteralPath $portableGit) {
        Write-Host "配置済みのPortable Gitを使用します: $portableGit"
        return $portableGit
    }

    $version = '2.55.0.5'
    $tag = 'v2.55.0.windows.5'
    $archiveName = "PortableGit-$version-64-bit.7z.exe"
    $downloadUrl = "https://github.com/git-for-windows/git/releases/download/$tag/$archiveName"
    $expectedHash = '5AA8A20F6E9ABB2C755F0E73C91C687701A46B309AD84A0CA6509380FA4AE290'
    $archivePath = Join-Path $ApplicationRoot ".runtime\downloads\$archiveName"

    Write-SetupStep "Portable Git $version をダウンロードしています"
    Invoke-VerifiedDownload -Uri $downloadUrl -Destination $archivePath -Sha256 $expectedHash

    Write-SetupStep 'Portable Gitをアプリケーション内へ展開しています'
    New-Item -ItemType Directory -Path $portableGitRoot -Force | Out-Null
    $process = Start-Process `
        -FilePath $archivePath `
        -ArgumentList @(('-o"{0}"' -f $portableGitRoot), '-y') `
        -Wait `
        -PassThru `
        -WindowStyle Hidden
    if ($process.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $portableGit)) {
        throw "Portable Gitの展開に失敗しました（終了コード: $($process.ExitCode)）。"
    }

    return $portableGit
}
