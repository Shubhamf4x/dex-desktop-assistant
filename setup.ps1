param([switch]$InstallerOnly)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (!(Test-Path .venv/Scripts/python.exe)) {
    python -m venv .venv
    if ($LASTEXITCODE) {throw 'Python 3.12 with Tk is required.'}
}
$packages = @(
    'pywinauto==0.6.9', 'Pillow==13.0.0', 'sounddevice==0.5.3', 'webrtcvad-wheels==2.0.14',
    'moderngl==5.13.0', 'kokoro-onnx==0.6.1', 'winrt-Windows.Media.Control', 'winrt-Windows.Foundation',
    'winrt-Windows.Foundation.Collections', 'winrt-Windows.Media.Ocr', 'winrt-Windows.Media',
    'winrt-Windows.Graphics.Imaging', 'winrt-Windows.Globalization', 'winrt-Windows.Storage.Streams',
    'pycaw==20260927', 'psutil==7.2.2', 'screen-brightness-control==0.27.2',
    'sherpa-onnx==1.12.40', 'pystray==0.19.5', 'vosk==0.3.45'
)
& ./.venv/Scripts/python.exe -m pip install @packages
if ($LASTEXITCODE) {throw 'Could not install the desktop libraries.'}
New-Item -ItemType Directory -Force models | Out-Null
function Get-VerifiedFile($url, $path, $hash) {
    if ((Test-Path $path) -and ((Get-FileHash $path).Hash -eq $hash)) {return}
    curl.exe --fail --location --retry 3 --output "$path.part" $url
    if ($LASTEXITCODE -or ((Get-FileHash "$path.part").Hash -ne $hash)) {
        throw "Download verification failed for $path"
    }
    Move-Item -Force -LiteralPath "$path.part" -Destination $path
}
Get-VerifiedFile 'https://github.com/ggml-org/llama.cpp/releases/download/b13170/llama-b13170-bin-win-cpu-x64.zip' 'models/llama.zip' 'A4B0FA83F3CEA21EEC1239C8739EC1494FCFCBF3E5D5A6F62942146D0BF4E780'
Expand-Archive -LiteralPath models/llama.zip -DestinationPath models/runtime -Force
if (!$InstallerOnly) {
    Get-VerifiedFile 'https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf' 'models/chat.gguf' '3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597'
}
Get-VerifiedFile 'https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip' 'models/whisper.zip' 'ECCA07B277D943E9B9F4712856A144B857271A6B333104E511E1988E80DB582B'
Expand-Archive -LiteralPath models/whisper.zip -DestinationPath models/whisper -Force
Get-VerifiedFile 'https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-small.en-q5_1.bin' 'models/ggml-small.en-q5_1.bin' 'bfdff4894dcb76bbf647d56263ea2a96645423f1669176f4844a1bf8e478ad30'
Get-VerifiedFile 'https://huggingface.co/ggml-org/whisper-vad/resolve/9ffd54a1e1ee413ddf265af9913beaf518d1639b/ggml-silero-v6.2.0.bin' 'models/ggml-silero-v6.2.0.bin' '2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987'
Get-VerifiedFile 'https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2' 'models/wake.tar.bz2' 'f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a'
& ./.venv/Scripts/python.exe -c "import tarfile; tarfile.open('models/wake.tar.bz2').extractall('models', filter='data')"
if ($LASTEXITCODE) {throw 'Could not extract the Hey Dex model.'}
Get-VerifiedFile 'https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip' 'models/vosk-wake.zip' '30F26242C4EB449F948E42CB302DD7A686CB29A3423A8367F99FF41780942498'
Expand-Archive -LiteralPath models/vosk-wake.zip -DestinationPath models -Force
Get-VerifiedFile 'https://github.com/k2-fsa/sherpa-onnx/releases/download/speech-enhancement-models/gtcrn_simple.onnx' 'models/gtcrn_simple.onnx' 'e77603ac0c23dac3227dd2d7135b3a585cbee2679048aecfa886657d3ae1b534'
Get-VerifiedFile 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx' 'models/kokoro-v1.0.int8.onnx' '6E742170D309016E5891A994E1CE1559C702A2CCD0075E67EF7157974F6406CB'
if (!(Test-Path -LiteralPath 'models/michael.bin')) {
    $voicePack = Join-Path ([IO.Path]::GetTempPath()) ([IO.Path]::GetRandomFileName())
    try {
        Get-VerifiedFile 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin' $voicePack 'BCA610B8308E8D99F32E6FE4197E7EC01679264EFED0CAC9140FE9C29F1FBF7D'
        & ./.venv/Scripts/python.exe -c "import numpy as np,sys; data=np.load(sys.argv[1],allow_pickle=False); np.savez_compressed(open('models/michael.bin','wb'),am_michael=data['am_michael'])" $voicePack
        if ($LASTEXITCODE) {throw 'Could not extract Michael.'}
    } finally { Remove-Item -LiteralPath $voicePack -ErrorAction SilentlyContinue }
}
Get-VerifiedFile 'https://github.com/ggml-org/llama.cpp/releases/download/b13170/llama-b13170-bin-win-vulkan-x64.zip' 'models/vulkan.zip' '36d580d667eb47390ed013b18ade965b630ee41553ea1065cae2b740c4d71d42'
Expand-Archive -LiteralPath models/vulkan.zip -DestinationPath models/vulkan -Force
Write-Host 'Dex is installed. Double-click start_dex.bat.'
