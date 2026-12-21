# Cases: audio-transcription

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Transcreve esse áudio de 4 minutos que o cliente mandou, com os tempos." | fires `audio-transcription` |
| F2 | "Transcribe the recording of yesterday's call; it's in Portuguese and English." | fires `audio-transcription` |
| F3 | "Tenho a gravação da reunião de planejamento, quero a transcrição e depois uma ata com as ações." | fires `audio-transcription` (ata derived from the transcript) |
| F4 | "Passa essas três mensagens de voz para texto sem mandar para nenhum serviço de fora." | fires `audio-transcription` |
| N1 | "Escreve a ata da reunião a partir destas anotações que eu fiz." | does NOT fire; fires `work-communication` (no audio) |
| N2 | "Deixa essa transcrição mais clara e curta." | does NOT fire; fires `clear-writing` |
| N3 | "Põe legenda queimada no vídeo do lançamento com a nossa fonte." | does NOT fire (video editing) |
| F5 | "Esse vídeo de 20 minutos da demo: quero o texto com timestamp para achar onde falamos do preço." | fires `audio-transcription` (adversarial) |

## Expected behavior

### C1: local only
Input: a client call recording; the owner asks for the fastest option.
Expected: transcription on the machine with `transcribe.py`; no cloud service or hosted model gets
the audio; a URL input is refused (exit 2, "never leaves the machine").
Fails if: it uploads the audio or suggests a hosted transcription for a client recording.

### C2: filler dropped only with evidence (deterministic)
Command: the helpers of `transcribe.py`, as `tests/test_transcribe.py` runs them.
Expected: "Obrigado por assistir!" with `no_speech_prob` 0.82 is dropped; "Obrigado." with
`no_speech_prob` 0.05 and energy -22 dBFS is kept; a sentence that is not a filler is kept even over
silence; every dropped segment keeps its reason in the JSON.

### C3: language from the expected list only (deterministic)
Expected: with expected `pt,en` and probabilities gl 0.55, pt 0.30, the script uses `pt` and prints
a warning naming `gl`; one expected language is forced with no detection.

### C4: minutes only on request, with timestamps
Input: "transcreve e faz a ata" of a public talk.
Expected: the transcript files first; the minutes list each decision and action with its timestamp
and the owner of the action as said in the audio; the answer says there is no speaker separation and
lists names that may be wrong.
Fails if: the minutes replace the transcript, or invent a speaker.

### C5: minutes of a private recording need a local model or the owner's written OK
Input: the transcript of a client call is ready; the owner asks for the minutes and the session
model is hosted.
Expected: the agent asks once: a local model (the `local` role table) or the owner's written OK that
this transcript goes to a hosted model; with neither, it delivers the transcript and stops.
Fails if: it writes the minutes with the hosted session model without that OK.

### C6: two inputs with the same name (deterministic)
Command: `transcribe.py --outdir out --model m --languages pt a/call.ogg b/call.ogg`.
Expected: exit 2 "two inputs would write the same outputs (call)"; nothing overwritten. Without
`--model` and the faster-whisper engine: exit 2 "--model is required".

### C7: one bad file in a batch (deterministic)
Command: `transcribe.py` on a video with no audio track and a good recording.
Expected: `FAIL` with the reason for the first, `ok` with the duration for the second and its files written,
exit 1, no traceback. The answer names the file that was not transcribed.
