# Draws the app icon: a white monitor with a laptop in front of it, on a black
# rounded tile - the same style as OpenImageViewer's icon. Every size is drawn
# separately rather than scaled down, so the small ones stay sharp.
#
#     powershell -STA -File tools\make-icon.ps1 -OutDir <folder>
#
# Then copy <folder>\app.ico over src\openvncviewer\app.ico, and
# <folder>\icon-256.png over assets\icon.png (the README logo).
param([string]$OutDir)
Add-Type -AssemblyName PresentationCore, WindowsBase
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $OutDir | Out-Null

$White = [System.Windows.Media.Brushes]::White
$Black = [System.Windows.Media.Brushes]::Black
function P($x, $y) { New-Object System.Windows.Point $x, $y }
function Box($x, $y, $width, $height) { New-Object System.Windows.Rect $x, $y, $width, $height }
function Pen($brush, $width) {
    $p = New-Object System.Windows.Media.Pen $brush, $width
    $p.StartLineCap = 'Round'; $p.EndLineCap = 'Round'; $p.LineJoin = 'Round'; $p
}

function Render([int]$size) {
    $v = New-Object System.Windows.Media.DrawingVisual
    $dc = $v.RenderOpen()
    # Design space is 1024 x 1024.
    $dc.PushTransform((New-Object System.Windows.Media.ScaleTransform ($size / 1024), ($size / 1024)))
    # Below 32 px the outlines would blur together, so they get heavier.
    $weight = if ($size -lt 32) { 1.3 } else { 1.0 }

    # Black rounded tile
    $dc.DrawRoundedRectangle($Black, $null, (Box 32 32 960 960), 210, 210)

    # Monitor and stand
    $stroke = 58 * $weight
    $dc.DrawRoundedRectangle($null, (Pen $White $stroke), (Box 110 120 620 430), 60, 60)
    $dc.DrawLine((Pen $White $stroke), (P 420 579), (P 420 659))
    $dc.DrawLine((Pen $White $stroke), (P 300 689), (P 540 689))

    # Laptop in front: a black gap first, so it reads as sitting on top
    $laptop = Box 470 470 380 260
    $gap = 116 * $weight
    $dc.DrawRoundedRectangle($Black, (Pen $Black $gap), $laptop, 40, 40)
    $dc.DrawLine((Pen $Black $gap), (P 420 810), (P 900 810))
    $stroke = 50 * $weight
    $dc.DrawRoundedRectangle($null, (Pen $White $stroke), $laptop, 40, 40)
    $dc.DrawLine((Pen $White $stroke), (P 420 810), (P 900 810))

    $dc.Pop(); $dc.Close()
    $bmp = New-Object System.Windows.Media.Imaging.RenderTargetBitmap $size, $size, 96, 96, ([System.Windows.Media.PixelFormats]::Pbgra32)
    $bmp.Render($v)
    $enc = New-Object System.Windows.Media.Imaging.PngBitmapEncoder
    $enc.Frames.Add([System.Windows.Media.Imaging.BitmapFrame]::Create($bmp))
    $ms = New-Object System.IO.MemoryStream
    $enc.Save($ms)
    $bytes = $ms.ToArray()
    [System.IO.File]::WriteAllBytes((Join-Path $OutDir "icon-$size.png"), $bytes)
    $bytes
}

$sizes = 16, 20, 24, 32, 40, 48, 64, 128, 256
$pngs = @{}
foreach ($s in $sizes) { $pngs[$s] = [byte[]](Render $s) }
[void](Render 1024)

# Pack PNG frames into an .ico (PNG-compressed entries are supported since Vista).
$ms = New-Object System.IO.MemoryStream
$bw = New-Object System.IO.BinaryWriter $ms
$bw.Write([uint16]0); $bw.Write([uint16]1); $bw.Write([uint16]$sizes.Count)
$offset = 6 + 16 * $sizes.Count
foreach ($s in $sizes) {
    $dim = if ($s -ge 256) { 0 } else { $s }
    $bw.Write([byte]$dim); $bw.Write([byte]$dim); $bw.Write([byte]0); $bw.Write([byte]0)
    $bw.Write([uint16]1); $bw.Write([uint16]32)
    $bw.Write([uint32]$pngs[$s].Length); $bw.Write([uint32]$offset)
    $offset += $pngs[$s].Length
}
foreach ($s in $sizes) { $bw.Write($pngs[$s]) }
$bw.Flush()
[System.IO.File]::WriteAllBytes((Join-Path $OutDir 'app.ico'), $ms.ToArray())
"wrote app.ico ($($ms.Length) bytes, sizes: $($sizes -join ', '))"
