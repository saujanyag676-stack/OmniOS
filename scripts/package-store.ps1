<#
.SYNOPSIS
Build an unsigned MSIX for Microsoft Store certification from a verified OmniOS release.
.DESCRIPTION
Use Identity Name, Publisher and Publisher display name from Partner Center.
Microsoft signs the package after certification. For local packaging checks only,
the test identity produces an archive under .omnios-dev instead of release.
#>
[CmdletBinding(DefaultParameterSetName = 'Store')]
param(
    [Parameter(Mandatory, ParameterSetName = 'Store')][string]$IdentityName,
    [Parameter(Mandatory, ParameterSetName = 'Store')][string]$Publisher,
    [Parameter(Mandatory, ParameterSetName = 'Store')][string]$PublisherDisplayName,
    [Parameter(Mandatory, ParameterSetName = 'Test')][switch]$TestPackage,
    [string]$MakeAppx = 'makeappx.exe',
    [string]$SevenZip = '7z.exe'
)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$version = (Get-Content "$root/src-tauri/tauri.conf.json" -Raw | ConvertFrom-Json).version
$release = "$root/release/v$version"
$file = "OmniOS-$version-Windows-x64-setup.exe"
$installer = Join-Path $release $file
$digest = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash
if ("$digest  $file" -notin (Get-Content "$release/SHA256SUMS.txt")) {
    throw "Installer checksum does not match $file."
}
if ($TestPackage) {
    $IdentityName = 'OmniOS.PackagingTest'
    $Publisher = 'CN=OmniOS Packaging Test'
    $PublisherDisplayName = 'OmniOS Packaging Test'
}
if ($IdentityName -eq 'OmniOS.PackagingTest' -and !$TestPackage) {
    throw 'Supply the real Store identity or use -TestPackage.'
}

$work = New-Item -ItemType Directory -Path "$root/.omnios-dev/msix-$([guid]::NewGuid())"
$stage = New-Item -ItemType Directory -Path "$work/package"
try {
    # The NSIS plug-in directory is installer-only. Keep the runtime beside the desktop binary.
    & $SevenZip x $installer "-o$stage" -y -bso0 omnios.exe omnios-service.exe WebView2Loader.dll third-party.md 'qemu/*' 'media/*'
    if ($LASTEXITCODE) { throw 'Installer extraction failed.' }
    foreach ($file in 'omnios.exe', 'omnios-service.exe', 'qemu/qemu-img.exe', 'qemu/qemu-system-x86_64.exe', 'qemu/share/bios-256k.bin', 'media/*.iso') {
        if (!(Test-Path "$stage/$file" -PathType Leaf)) { throw "Missing $file" }
    }

    Add-Type -AssemblyName System.Drawing
    $icon = [Drawing.Image]::FromFile("$root/src-tauri/icons/master.png")
    try {
        foreach ($size in 44, 50, 150) {
            $image = [Drawing.Bitmap]::new($icon, $size, $size)
            try { $image.Save("$stage/Logo$size.png", [Drawing.Imaging.ImageFormat]::Png) }
            finally { $image.Dispose() }
        }
    } finally { $icon.Dispose() }

    [xml]$manifest = Get-Content "$PSScriptRoot/store-manifest.xml" -Raw
    $manifest.Package.Identity.Name = $IdentityName
    $manifest.Package.Identity.Publisher = $Publisher
    $manifest.Package.Identity.Version = "$version.0"
    $manifest.Package.Properties.PublisherDisplayName = $PublisherDisplayName
    $manifest.Save("$stage/AppxManifest.xml")
    $archive = "$work/OmniOS-$version-x64.msix"
    & $MakeAppx pack /d $stage.FullName /p $archive /o
    if ($LASTEXITCODE) { throw 'MSIX packaging failed.' }
    $destination = if ($TestPackage) { "$root/.omnios-dev/OmniOS-test.msix" } else { "$release/OmniOS-$version-Store-x64.msix" }
    Move-Item -LiteralPath $archive -Destination $destination -Force
    Get-Item -LiteralPath $destination
} finally {
    Remove-Item -LiteralPath $work.FullName -Recurse -Force
}
