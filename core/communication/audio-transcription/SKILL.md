---
name: audio-transcription
description: >-
  Transcribes audio or video on the local machine (faster-whisper or whisper.cpp), never sending
  the audio out: language detection limited to the expected languages, filler hallucinations dropped
  only when no-speech or energy shows silence, text with timestamps; summary or minutes derived on
  request. Use for a voice message, a meeting or call recording, a video to text. Not live
  dictation. Gatilhos: "transcreve esse áudio", "transcrição da reunião", "ata da gravação",
  "mensagem de voz", "transcribe this recording", "meeting minutes from audio".
---

# audio-transcription

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

A recording of a client call or a personal message is private data. A cloud transcription service
copies it to a third party; a multimodal model summarizes and "corrects" speech when the reader needs
the literal words. This skill transcribes on the machine with an open speech model, keeps the
timestamps so every quote can be checked against the audio, and removes only the hallucinations the
audio itself disproves.

## Step 0. Inputs

1. The files (local paths only; a URL is refused: download it yourself first, with the owner's OK).
2. The expected languages of the speakers (`--languages pt` or `pt,en`; profile
   `transcription.languages`). Ask once when neither the profile nor the request says; never let detection pick from every language.
3. Names, products and acronyms the speakers use, for `--prompt` (spelling help, not content).
4. Profile, when one exists: `records.transcripts` (where outputs go; default a folder next to the
   input, never inside a repository). Retention of recordings: House rules, else ask once.

Roles: `mechanical` runs the script and reads its output. A summary or minutes of a PRIVATE
recording (client, personal, internal meeting) is written by a local model (the table `../_roles.local.yaml`, when
`roles.tools` of the profile lists `local` and the role is not `unset`) or, only after the owner says in writing that this transcript may go to
a hosted model, by the `standard` role. A public recording needs no such OK.

## Step 1. Check the files

`ffprobe -v error -show_entries format=duration -of csv=p=0 <file>` per file. Tell the owner which
file has which duration (voice messages often have near-identical names, and swapped names give a
right transcript of the wrong file). No `ffprobe`: the script prints the duration at the end.

## Step 2. Transcribe locally

```bash
uv run "$SKILLS_DIR/audio-transcription/scripts/transcribe.py" --outdir <dir> --languages pt,en --model <name> --prompt "<names, acronyms>" <file> [<file> ...]
```

- Default engine `faster-whisper`, int8 on CPU, voice activity filter on. `--model` comes from the
  profile (`transcription.model`), else the `default` of `$SKILLS_DIR/_speech.yaml` (the speech model table).
  `uv` installs the pinned dependencies on the first run; the model weights download once (about
  1.6 GB) and are the only network access. `--offline` refuses any download (the model must be in
  the local cache).
- `--engine whisper.cpp --wcpp-bin <whisper-cli> --wcpp-model <ggml file>` for a machine with
  whisper.cpp; it needs `ffmpeg`. Engines and versions: `references/tools.md`.
- One expected language is forced. Several: the most probable of the list wins (`--engine whisper.cpp` reports
  one language only: when it is outside the list, the first of the list is used, so put the main one first); a language outside
  the list that the model rates above 0.5 is printed as `warn`, never chosen (often an accent or code
  switching).
- A recording longer than about 2 minutes runs in the background with a deadline; read its log once
  after 1 or 2 minutes to catch an early error, not in a loop.

## Step 3. Hallucinations

Speech models trained on subtitled video write subtitle phrases over silence and music ("obrigado por assistir", "thanks for
watching"). The script drops a segment only when BOTH hold: its text is a phrase of
`references/fillers.txt` (or `--fillers FILE`), and the audio shows nobody spoke there
(`no_speech_prob` >= 0.6, or energy <= -45 dBFS). The same phrase over real speech stays: people do
say "obrigado". Every dropped segment is kept in `<name>.json` with its reason. The same text 3 times
in a row is marked `suspect`, not dropped: check it against the audio before quoting it.

## Step 4. Deliver

1. Per file: language used, duration, word count, dropped and suspect counts, the speed the script printed,
   and the paths of `<name>.txt`, `<name>.timestamps.txt` and `<name>.json`. A `FAIL` line is a file not
   transcribed (exit 1): name it with its reason; the others are done.
2. Say what the transcript cannot do: there is no speaker separation; noise, overlapping speech and
   distance from the microphone lower accuracy; proper names and acronyms that probably came out
   wrong are listed for the owner to confirm.
3. Derived text only on request: a summary, minutes or an action list is written from the
   `.timestamps.txt`, each decision or action with its timestamp, in the shape of `work-communication`
   (minutes) and the style of `clear-writing`. Never present a summary as the transcript. For a
   private recording, first ask the owner which way: a local model, or a hosted one with the owner's
   written OK for this transcript; with neither, deliver the transcript and stop there.
4. Private recording (client, personal): say where the audio and the outputs are and offer to delete
   them after the retention the profile sets; never copy them to a shared folder, a tracker or a
   notes vault without the owner's OK.

## Never

- Send the audio to a cloud service or a hosted model; send the transcript of a private recording to
  one without the owner's written OK for that transcript.
- Drop a segment only because its text looks like a filler, without the no-speech or energy evidence.
- Let detection choose a language outside the expected list.
- Quote a `suspect` segment without checking it against the audio.
- Deliver a summary or minutes without the transcript and its timestamps beside them.
