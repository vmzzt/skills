# Tools: audio-transcription

| Job | Tool | Version checked 2026-12-18 |
|---|---|---|
| Transcription in process (CPU or GPU) | faster-whisper (CTranslate2 Whisper) | 1.x, pinned `>=1.1,<2` in the script header |
| Audio decoding for faster-whisper | PyAV | pinned `<16` (16 changed an argument faster-whisper 1.x passes) |
| Transcription with a native binary | whisper.cpp `whisper-cli` with a ggml model | current release |
| Conversion to 16 kHz mono WAV (whisper.cpp) | ffmpeg | current release |
| Duration of a file | ffprobe | current release |
| Running the script with its pinned dependencies | uv (`uv run` reads the inline header) | current release |

## Default model

The model for faster-whisper is the `default` of `install/speech.yaml` (installed as `_speech.yaml`;
`draft` for a quick draft), reviewed 2026-12-18; the script prints the speed it measured on your
machine. A profile sets its own in `transcription.model`. The model name lives in that table and in
the profile, never in `SKILL.md`, the script or this file (CONTRACT section 3: model names only in
`install/roles.*.yaml` and `install/speech.yaml`).

## Pitfalls

- `uv` picks a Python without wheels for the runtime of the model on some machines: the header pins
  `<3.14`; if it still fails, `uv run --python 3.12 ...`.
- A recording with long silence and music produces the filler phrases; the voice activity filter of
  faster-whisper removes most, the filter of Step 3 the rest, only where the audio proves silence.
- Live dictation with a hotkey is a different job (a desktop app); this skill transcribes recorded files.

## Sources

- https://github.com/SYSTRAN/faster-whisper
- https://github.com/ggml-org/whisper.cpp
- Radford, A. et al. "Robust Speech Recognition via Large-Scale Weak Supervision". 2022.
