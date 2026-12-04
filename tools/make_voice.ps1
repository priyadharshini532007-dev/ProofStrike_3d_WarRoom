# tools/make_voice.ps1 - narration WAVs for the demo video with the built-in Windows voice (no downloads).
# In: art/video/narration.json  Out: art/video/voice/<segment>.wav
param([string]$Voice = "Microsoft David Desktop")
Add-Type -AssemblyName System.Speech
$root = Split-Path -Parent $PSScriptRoot
$lines = Get-Content -Raw -Encoding UTF8 "$root\art\video\narration.json" | ConvertFrom-Json
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice($Voice)
$s.Rate = 0
foreach ($p in $lines.PSObject.Properties) {
  $s.SetOutputToWaveFile("$root\art\video\voice\$($p.Name).wav")
  $s.Speak($p.Value)
}
$s.SetOutputToNull()
"voice done"
