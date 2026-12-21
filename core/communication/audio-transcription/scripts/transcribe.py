#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["faster-whisper>=1.1,<2", "av<16"]
# ///
"""Local transcription of audio or video files. The audio never leaves the machine.

Engines:
  faster-whisper (default)  in-process; the only network access is the first download of the model
                            weights (none with --offline, which needs the model in the local cache)
  whisper.cpp               a local whisper-cli binary (--wcpp-bin) and a ggml model file (--wcpp-model);
                            ffmpeg converts the input to 16 kHz mono WAV in a temporary folder

Language: --languages pt,en lists the languages the speakers use. One language: forced, no detection.
Several: detection is limited to that list (the most probable of them wins); a language outside the
list that the model rates above 0.5 is written as a warning, never chosen.

Hallucination filter: a segment is dropped only when its text is a known filler phrase (the list in
../references/fillers.txt plus --fillers FILE) AND the audio says nobody spoke there (no_speech_prob
>= --no-speech, or segment energy <= --silence-dbfs). A filler phrase over real speech is kept. Other
suspicious segments (the same text 3 times in a row) are kept and marked "suspect" in the JSON.

Output per input, in --outdir: <name>.txt (plain text), <name>.timestamps.txt ([hh:mm:ss.mmm -->
hh:mm:ss.mmm] text), <name>.json (segments, dropped segments with the reason, language decision).

Usage:
  transcribe.py --outdir DIR --languages pt,en --model NAME FILE [FILE ...] [--prompt TEXT]
                [--engine faster-whisper|whisper.cpp] [--wcpp-bin PATH --wcpp-model PATH] [--offline]
Exit 0 every file transcribed, 1 a file failed, 2 usage error (missing file, URL input, missing engine).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import wave

RATE = 16000
HERE = os.path.dirname(os.path.abspath(__file__))
FILLERS = os.path.join(os.path.dirname(HERE), "references", "fillers.txt")
LANG = re.compile(r"[a-z]{2,3}")


class Once(argparse.Action):
    """An option given twice is a usage error, never a silent "the last one wins"."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "_seen_" + self.dest, False):
            parser.error(f"{option_string} given more than once; pass one value")
        if isinstance(values, float) and (values != values or values in (float("inf"), float("-inf"))):
            parser.error(f"{option_string} must be a finite number, got {values}")
        setattr(namespace, "_seen_" + self.dest, True)
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    """ArgumentParser whose value options (action store) each accept one occurrence."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)


# ---- pure helpers (tested without a model) ---------------------------------------------------------

def normalize(text):
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def load_fillers(*paths):
    out = set()
    for p in paths:
        if p and os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                for line in f:
                    line = line.split("#", 1)[0].strip()
                    if line:
                        out.add(normalize(line))
    return out


def dbfs(samples):
    """Energy of a segment in dB relative to full scale (float samples in -1..1). Silence -> -inf."""
    n = len(samples)
    if not n:
        return float("-inf")
    if hasattr(samples, "dtype"):  # a numpy array from the decoder: vector math, same formula
        rms = float((samples.astype("float64") ** 2).mean()) ** 0.5
    else:
        rms = math.sqrt(sum(float(x) * float(x) for x in samples) / n)
    return 20 * math.log10(rms) if rms > 0 else float("-inf")


def drop_reason(text, fillers, no_speech_prob=None, energy_dbfs=None, no_speech=0.6, silence_dbfs=-45.0):
    """Why a segment is a hallucination to drop, or None to keep it. Both conditions must hold."""
    if normalize(text) not in fillers:
        return None
    if no_speech_prob is not None and no_speech_prob >= no_speech:
        return f"filler phrase and no_speech_prob {no_speech_prob:.2f} >= {no_speech}"
    if energy_dbfs is not None and energy_dbfs <= silence_dbfs:
        return f"filler phrase and energy {energy_dbfs:.1f} dBFS <= {silence_dbfs}"
    return None


def pick_language(probs, expected):
    """probs: [(lang, p)]. Returns (language, probability, warning or None), chosen only from expected."""
    if len(expected) == 1:
        return expected[0], None, None
    ranked = sorted(probs, key=lambda x: -x[1])
    inside = [x for x in ranked if x[0] in expected]
    lang, p = inside[0] if inside else (expected[0], 0.0)
    warn = None
    if ranked and ranked[0][0] not in expected and ranked[0][1] > 0.5:
        warn = f"model rates '{ranked[0][0]}' at {ranked[0][1]:.2f}, outside the expected {','.join(expected)}; used '{lang}'"
    return lang, p, warn


def stamp(seconds):
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def mark_suspects(segments):
    """The same text 3 or more times in a row is a decoding loop: keep it, mark it."""
    run = 1
    for i in range(1, len(segments)):
        same = normalize(segments[i]["text"]) == normalize(segments[i - 1]["text"]) and segments[i]["text"].strip()
        run = run + 1 if same else 1
        if run >= 3:
            for j in range(i - run + 1, i + 1):
                segments[j]["suspect"] = "same text 3 or more times in a row"
    return segments


def render(segments):
    kept = [s for s in segments if not s.get("dropped")]
    plain = " ".join(s["text"].strip() for s in kept if s["text"].strip())
    stamped = "\n".join(f"[{stamp(s['start'])} --> {stamp(s['end'])}] {s['text'].strip()}" for s in kept)
    return plain + "\n", stamped + "\n"


# ---- engines --------------------------------------------------------------------------------------

def load_faster_whisper(a):
    """Load the model once for every file; its time is not counted in the speed of a file."""
    try:
        from faster_whisper import WhisperModel, decode_audio
    except ImportError:
        raise SystemExit("transcribe.py: faster-whisper is not installed; run with `uv run` (the header lists it) "
                         "or `pip install 'faster-whisper>=1.1,<2' 'av<16'`")
    return WhisperModel(a.model, device=a.device, compute_type=a.compute_type, local_files_only=a.offline), decode_audio


def run_faster_whisper(path, a, fillers, loaded):
    model, decode_audio = loaded
    audio = decode_audio(path, sampling_rate=RATE)
    expected = a.languages
    warn, prob = None, None
    if len(expected) == 1:
        lang = expected[0]
    else:
        try:
            _, _, probs = model.detect_language(audio)
        except (AttributeError, TypeError):  # older releases: read the probabilities of a short pass
            _, info = model.transcribe(audio[: 30 * RATE], language=None)
            probs = info.all_language_probs or []
        lang, prob, warn = pick_language(list(probs), expected)
    segs, info = model.transcribe(audio, language=lang, vad_filter=True, initial_prompt=a.prompt or None,
                                  condition_on_previous_text=False, beam_size=5)
    out = []
    for s in segs:
        energy = dbfs(audio[int(s.start * RATE): int(s.end * RATE)])
        rec = {"start": s.start, "end": s.end, "text": s.text, "no_speech_prob": s.no_speech_prob,
               "avg_logprob": s.avg_logprob, "energy_dbfs": None if energy == float("-inf") else round(energy, 1)}
        reason = drop_reason(s.text, fillers, s.no_speech_prob, energy, a.no_speech, a.silence_dbfs)
        if reason:
            rec["dropped"] = reason
        out.append(rec)
    return out, {"language": lang, "probability": prob, "warning": warn, "duration_s": len(audio) / RATE}


def wav_dbfs(wav_path, start, end):
    with wave.open(wav_path, "rb") as w:
        if w.getsampwidth() != 2:
            return None
        w.setpos(min(int(start * w.getframerate()), w.getnframes()))
        frames = w.readframes(max(0, int((end - start) * w.getframerate())))
    vals = [int.from_bytes(frames[i:i + 2], "little", signed=True) / 32768 for i in range(0, len(frames) - 1, 2)]
    return dbfs(vals)


def run_whisper_cpp(path, a, fillers, loaded=None):
    if not (a.wcpp_bin and a.wcpp_model and os.path.isfile(a.wcpp_model) and shutil.which(a.wcpp_bin)):
        raise SystemExit("transcribe.py: whisper.cpp needs --wcpp-bin (whisper-cli on PATH or a path) and --wcpp-model (a local ggml file)")
    if not shutil.which("ffmpeg"):
        raise SystemExit("transcribe.py: whisper.cpp needs ffmpeg to convert the input to 16 kHz WAV")
    with tempfile.TemporaryDirectory(prefix="transcribe-") as tmp:
        wav, base = os.path.join(tmp, "in.wav"), os.path.join(tmp, "out")
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path, "-ar", str(RATE), "-ac", "1",
                        "-c:a", "pcm_s16le", wav], check=True)
        lang_arg = a.languages[0] if len(a.languages) == 1 else "auto"
        cmd = [a.wcpp_bin, "-m", a.wcpp_model, "-f", wav, "-l", lang_arg, "-ojf", "-of", base]
        if a.prompt:
            cmd += ["--prompt", a.prompt]
        subprocess.run(cmd, check=True, capture_output=True)
        with open(base + ".json", encoding="utf-8") as f:
            data = json.load(f)
        lang = (data.get("result") or {}).get("language") or lang_arg
        warn = None
        if lang not in a.languages:
            warn = f"whisper.cpp detected '{lang}', outside the expected {','.join(a.languages)}; forced '{a.languages[0]}'"
            lang = a.languages[0]
            cmd[cmd.index("-l") + 1] = lang
            subprocess.run(cmd, check=True, capture_output=True)
            with open(base + ".json", encoding="utf-8") as f:
                data = json.load(f)
        with wave.open(wav, "rb") as w:
            duration = w.getnframes() / w.getframerate()
        out = []
        for s in data.get("transcription", []):
            start, end = s["offsets"]["from"] / 1000, s["offsets"]["to"] / 1000
            energy = wav_dbfs(wav, start, end)
            rec = {"start": start, "end": end, "text": s.get("text", ""), "no_speech_prob": None,
                   "energy_dbfs": None if energy in (None, float("-inf")) else round(energy, 1)}
            reason = drop_reason(rec["text"], fillers, None, energy, a.no_speech, a.silence_dbfs)
            if reason:
                rec["dropped"] = reason
            out.append(rec)
    return out, {"language": lang, "probability": None, "warning": warn, "duration_s": duration}


def main(argv=None):
    ap = OnceParser(description="Transcribe audio or video files locally, with timestamps.")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--languages", required=True, help="expected languages, ISO 639-1, comma separated (pt,en)")
    ap.add_argument("--engine", choices=["faster-whisper", "whisper.cpp"], default="faster-whisper")
    ap.add_argument("--model", help="model of faster-whisper (the reviewed default is in $SKILLS_DIR/_speech.yaml)")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--compute-type", default="int8")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--fillers")
    ap.add_argument("--no-speech", type=float, default=0.6)
    ap.add_argument("--silence-dbfs", type=float, default=-45.0)
    ap.add_argument("--wcpp-bin", default="whisper-cli")
    ap.add_argument("--wcpp-model")
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    a.languages = [x.strip() for x in a.languages.split(",") if x.strip()]
    if not a.languages or not all(LANG.fullmatch(x) for x in a.languages):
        ap.error("--languages takes ISO codes such as pt or pt,en")
    for f in a.files:
        if re.match(r"^[a-z][a-z0-9+.-]*://", f, re.I):
            ap.error(f"{f} is a URL: this skill transcribes local files only; the audio never leaves the machine")
        if not os.path.isfile(f):
            ap.error(f"file not found: {f}")
    if a.engine == "faster-whisper" and not a.model:
        ap.error("--model is required with faster-whisper (the reviewed default is in $SKILLS_DIR/_speech.yaml)")
    stems = [os.path.splitext(os.path.basename(f))[0] for f in a.files]
    clash = sorted({x for x in stems if stems.count(x) > 1})
    if clash:
        ap.error(f"two inputs would write the same outputs ({', '.join(clash)}): run them in separate --outdir")
    if a.fillers and not os.path.isfile(a.fillers):
        ap.error(f"--fillers file not found: {a.fillers}")
    if a.offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
    fillers = load_fillers(FILLERS, a.fillers)
    try:
        os.makedirs(a.outdir, exist_ok=True)
    except OSError as e:
        ap.error(f"--outdir {a.outdir}: {e.strerror}")
    failed = 0
    try:
        loaded = load_faster_whisper(a) if a.engine == "faster-whisper" else None
    except (OSError, RuntimeError, ValueError) as e:  # model not in cache with --offline, bad name, no memory
        print(f"FAIL model {a.model}: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    for f in a.files:
        t0 = time.time()
        try:
            segs, meta = (run_whisper_cpp if a.engine == "whisper.cpp" else run_faster_whisper)(f, a, fillers, loaded)
        except Exception as e:  # the decoders raise their own types; one bad file never stops the others
            said = (getattr(e, "stderr", None) or b"").decode("utf-8", "replace").strip()[-300:]
            hint = " (no audio track, or a truncated file?)" if isinstance(e, (IndexError, EOFError)) else ""
            print(f"FAIL {f}: {type(e).__name__}: {said or e}{hint}", file=sys.stderr)
            failed += 1
            continue
        segs = mark_suspects(segs)
        plain, stamped = render(segs)
        stem = os.path.join(a.outdir, os.path.splitext(os.path.basename(f))[0])
        with open(stem + ".txt", "w", encoding="utf-8") as o:
            o.write(plain)
        with open(stem + ".timestamps.txt", "w", encoding="utf-8") as o:
            o.write(stamped)
        with open(stem + ".json", "w", encoding="utf-8") as o:
            json.dump({"file": os.path.basename(f), "engine": a.engine, "model": a.model if a.engine == "faster-whisper" else a.wcpp_model,
                       **meta, "segments": segs}, o, ensure_ascii=False, indent=1)
        took = time.time() - t0
        dropped = sum(1 for s in segs if s.get("dropped"))
        suspect = sum(1 for s in segs if s.get("suspect"))
        speed = f", {took / meta['duration_s']:.2f}x real time without the model load" if meta.get("duration_s") else ""
        print(f"ok   {f}: language {meta['language']}, duration {stamp(meta['duration_s'])}, {len(plain.split())} words, {dropped} dropped, {suspect} suspect{speed}")
        if meta.get("warning"):
            print(f"warn {f}: {meta['warning']}")
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            sys.exit(2)
        raise
