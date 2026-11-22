#!/usr/bin/env python3
"""Abgleich von libftx (C++) mit der Python-Referenz.

Drei Prüfungen, jeweils gegen das unveränderte Python-Projekt:

1. **Nachrichten.** Packen, Entpacken und Tonfolgen über einen festen und
   einen zufälligen Textbestand, dazu tausende zufällige 77-Bit-Nutzlasten
   und die 50 Tonfolgen aus ft8_lib (``tests/reference_tones.json``).
   Erwartet: vollständige Übereinstimmung.
2. **Exakter Rechenweg.** ``ftx-decode --exact`` gegen ``decode_samples`` des
   Originals auf denselben Samples. Erwartet: zeilengleiche Ausgabe.
3. **Schneller Rechenweg.** Trefferquote und Fehlalarme auf synthetischen
   Slots mit bekanntem Inhalt (Empfindlichkeit je Störabstand, dicht
   belegtes Band, reines Rauschen) -- schneller Weg gegen exakten Weg.

Aufruf (aus dem Wurzelverzeichnis von Minimal-FTx)::

    .venv-ref/bin/python libftx/tests/compare_reference.py \\
        --ref ../temp_FTx-Decoder --build build

``--quick`` verkleinert die Stichproben für einen schnellen Durchlauf.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


# --- Hilfen -------------------------------------------------------------------


def write_float_wav(path: Path, samples: np.ndarray, rate: int = 12000) -> np.ndarray:
    """Schreibt 32-Bit-Float-WAV und liefert die tatsächlich gespeicherten
    Werte zurück -- beide Dekoder sollen exakt dieselben Samples sehen."""
    data = samples.astype("<f4")
    header = b"RIFF" + (36 + data.nbytes).to_bytes(4, "little") + b"WAVEfmt "
    header += (16).to_bytes(4, "little") + (3).to_bytes(2, "little") + (1).to_bytes(2, "little")
    header += rate.to_bytes(4, "little") + (rate * 4).to_bytes(4, "little")
    header += (4).to_bytes(2, "little") + (32).to_bytes(2, "little")
    header += b"data" + data.nbytes.to_bytes(4, "little")
    path.write_bytes(header + data.tobytes())
    return data.astype(np.float64)


def cpp_decode(build: Path, wav: Path, mode: str, threads: int, exact: bool = False) -> list:
    cmd = [str(build / "libftx" / "ftx-decode"), str(wav), "--mode", mode, "--threads", str(threads)]
    if exact:
        cmd.append("--exact")
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line.strip()]


def text_of(line: str) -> str:
    return line.split("~  ", 1)[1] if "~  " in line else line


def bits_str(bits) -> str:
    return "".join(str(int(b)) for b in bits)


# --- 1. Nachrichten -----------------------------------------------------------


FIXED_TEXTS = [
    "CQ DO6SJR JO31", "CQ DX DO6SJR JO31", "CQ 123 K1ABC FN42", "CQ POTA K1ABC FN42",
    "DL2ABC DO6SJR JO31", "DO6SJR DL2ABC -12", "DO6SJR DL2ABC R-09", "DO6SJR DL2ABC R+05",
    "DL2ABC DO6SJR RRR", "DL2ABC DO6SJR RR73", "DL2ABC DO6SJR 73", "DL2ABC DO6SJR",
    "K1ABC/R W9XYZ/R R FN42", "G4ABC/P PA9XYZ JO22", "G4ABC/P PA9XYZ/R JO22",
    "S51NOP DL2ABC JN75", "3DA0XYZ K1ABC -10", "3XA1B K1ABC -10", "QRZ K1ABC FN42", "DE K1ABC",
    "<PJ4/K1ABC> W9XYZ", "PJ4/K1ABC <W9XYZ> RR73", "CQ PJ4/K1ABC", "<W9XYZ> PJ4/K1ABC 73",
    "K1ABC RR73; W9XYZ <KH1/KH7Z> -12", "K1ABC RR73; W9XYZ <KH1/KH7Z> -13",
    "WA9XYZ KA1ABC R 16A EMA", "WA9XYZ KA1ABC 32H DX", "WA9XYZ KA1ABC R 16A XYZ",
    "TU; W9XYZ K1ABC R 579 MA", "W9XYZ K1ABC 559 0013", "W9XYZ K1ABC 529 8000",
    "<G4ABC/P> <PA9XYZ> R 570007 JO22DB", "<G4ABC> <PA9XYZ> 522047 IO91AA",
    "TNX BOB 73 GL", "HELLO WORLD", "73 GL", "A/B+C-D.E?F", "THIS IS FAR TOO LONG FOR FT8",
    "", "  cq   do6sjr   jo31 ", "DO6SJR DL2ABC -51", "DO6SJR DL2ABC +50", "CQ DO6SJR -10",
]

CALLS = ["K1ABC", "W9XYZ", "DL2ABC", "G4XYZ", "JA1QRS", "VK3DEF", "PY2GHI", "OH8JKL", "EA5MNO",
         "LA9PQR", "SP4STU", "F5VWX", "I2YZA", "OE3BCD", "DO6SJR", "S51NOP", "PJ4/K1ABC", "KH1/KH7Z"]
GRIDS = ["FN42", "JO62", "IO91", "PM95", "QF22", "GG66", "KP24", "IM98", "JO31", "RR73"]


def random_text(rng) -> str:
    a, b = rng.choice(CALLS, 2, replace=False)
    kind = int(rng.integers(0, 8))
    if kind == 0:
        return "CQ %s %s" % (a, rng.choice(GRIDS))
    if kind == 1:
        return "%s %s %s" % (a, b, rng.choice(GRIDS))
    if kind == 2:
        return "%s %s %+03d" % (a, b, rng.integers(-30, 30))
    if kind == 3:
        return "%s %s R%+03d" % (a, b, rng.integers(-30, 30))
    if kind == 4:
        return "%s %s %s" % (a, b, rng.choice(["RRR", "RR73", "73"]))
    if kind == 5:
        return "<%s> %s %s" % (a, b, rng.choice(["", "RRR", "RR73", "73"]))
    if kind == 6:
        return "%s RR73; %s <%s> %+03d" % (a, b, rng.choice(CALLS), 2 * rng.integers(-15, 16))
    return "".join(rng.choice(list(" 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ+-./?"), int(rng.integers(1, 14))))


def check_messages(ftx, build: Path, rng, n_random: int, n_payloads: int) -> bool:
    from ftx import message, encoder, protocol

    texts = FIXED_TEXTS + [random_text(rng) for _ in range(n_random)]
    payloads = [rng.integers(0, 2, 77, dtype=np.uint8) for _ in range(n_payloads)]
    reference = json.loads((Path(ftx.__file__).parent.parent / "tests" / "reference_tones.json").read_text())

    commands, expected = [], []
    hashes = message.CallsignHashes()  # dieselbe Reihenfolge wie im C++-Prozess

    def py(fn):
        try:
            return fn()
        except Exception:
            return "ERR"

    for t in texts:
        commands.append("pack " + t)
        expected.append(py(lambda: bits_str(message.pack(t, hashes))))
    for t in texts:
        for m in ("FT8", "FT4"):
            commands.append("tones %s %s" % (m, t))
            expected.append(py(lambda: "".join(str(int(x)) for x in encoder.message_to_tones(t, protocol.get_mode(m)))))
    packed = [e for e in expected[:len(texts)] if e != "ERR"]
    for b in packed + [bits_str(p) for p in payloads]:
        commands.append("unpack " + b)

        def unpack():
            msg = message.unpack(np.array([int(c) for c in b], dtype=np.uint8), hashes)
            return "%s|%s|%s|%s|%s" % (msg.text, msg.kind, msg.call_to, msg.call_de, msg.grid)
        expected.append(py(unpack))
    for case in reference:
        value = int(case["payload"], 16)
        b = "".join(str((value >> (79 - i)) & 1) for i in range(77))
        commands.append("ptones %s %s" % (case["mode"], b))
        expected.append(case["tones"])

    out = subprocess.run([str(build / "libftx" / "ftx-msg")], input="\n".join(commands) + "\n",
                         capture_output=True, text=True, check=True).stdout.splitlines()
    bad = [(c, e, g) for c, e, g in zip(commands, expected, out) if e != g]
    if len(out) != len(commands):
        bad.append(("(Zeilenzahl)", len(commands), len(out)))
    kinds = {}
    for c in commands:
        kinds[c.split(" ", 1)[0]] = kinds.get(c.split(" ", 1)[0], 0) + 1
    print("1. Nachrichten: %d Prüfungen (%s) -> %d Abweichungen"
          % (len(commands), ", ".join("%s %d" % kv for kv in kinds.items()), len(bad)))
    for c, e, g in bad[:15]:
        print("   ABWEICHUNG  %s\n      Python: %s\n      C++:    %s" % (c, e, g))
    return not bad


# --- Testslots ------------------------------------------------------------------


def sensitivity_slots(encoder, mode, snrs, trials, rng):
    """Wie tools/benchmark.py der Referenz: ein Signal je Slot."""
    import benchmark  # aus dem tools-Verzeichnis der Referenz
    out = []
    for snr in snrs:
        for _ in range(trials):
            text = benchmark.random_message(rng)
            freq = float(rng.uniform(400, 2600))
            latest = min(1.4, mode.slot_time - mode.duration - 0.1)
            start = float(rng.uniform(0.2, max(0.25, latest)))
            slot = encoder.make_slot(text, mode, freq, snr_db=snr, start_time=start,
                                     seed=int(rng.integers(1 << 30)))
            out.append(("%s %+.0f dB" % (mode.name, snr), mode, slot, [text]))
    return out


def crowded_slots(mode, n_slots, n_signals, rng):
    import crowded  # aus dem tools-Verzeichnis der Referenz
    out = []
    for _ in range(n_slots):
        slot, texts = crowded.build_slot(mode, n_signals, rng)
        out.append(("%s dicht" % mode.name, mode, slot, list(texts)))
    return out


def noise_slots(mode, n_slots, rng):
    return [("%s Rauschen" % mode.name, mode, rng.normal(0.0, 1.0, int(mode.slot_time * 12000)), [])
            for _ in range(n_slots)]


# --- 2. und 3. Dekodieren ---------------------------------------------------------


def run_slots(slots, work, build, args, decoder):
    """Dekodiert alle Slots mit schnellem und exaktem Weg, einige auch mit Python."""
    stats = {}
    line_checks = line_bad = 0
    t_fast = t_exact = t_py = 0.0
    python_left = args.python_slots
    for i, (group, mode, samples, truth) in enumerate(slots):
        wav = work / ("slot%03d.wav" % i)
        stored = write_float_wav(wav, samples)

        t0 = time.time()
        fast = cpp_decode(build, wav, mode.name, args.threads)
        t_fast += time.time() - t0
        t0 = time.time()
        exact = cpp_decode(build, wav, mode.name, args.threads, exact=True)
        wav.unlink()
        t_exact += time.time() - t0

        # Zeilenabgleich exakter Weg <-> Python, auf den ersten Slots jeder Art
        if python_left > 0 and (truth or group.endswith("Rauschen")) and i % 7 == 0:
            python_left -= 1
            t0 = time.time()
            py_lines = [d.format() for d in decoder.decode_samples(stored, mode)]
            t_py += time.time() - t0
            line_checks += 1
            if py_lines != exact:
                line_bad += 1
                print("   ZEILENABWEICHUNG %s (Slot %d)\n      Python: %s\n      C++:    %s"
                      % (group, i, py_lines, exact))

        s = stats.setdefault(group, {"sent": 0, "fast": 0, "exact": 0, "fa_fast": 0, "fa_exact": 0, "slots": 0})
        s["slots"] += 1
        s["sent"] += len(truth)
        for key, lines in (("fast", fast), ("exact", exact)):
            got = [text_of(line) for line in lines]
            s[key] += sum(1 for t in truth if t in got)
            s["fa_" + key] += sum(1 for g in got if g not in truth)
        print("\r   %d/%d Slots" % (i + 1, len(slots)), end="", flush=True)
    return stats, line_checks, line_bad, t_fast, t_exact, t_py


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", default=str(HERE.parents[2] / "temp_FTx-Decoder"), help="Python-Referenzprojekt")
    ap.add_argument("--build", default=str(HERE.parents[1] / "build"), help="CMake-Build-Verzeichnis")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--trials", type=int, default=12, help="Slots je Störabstand")
    ap.add_argument("--python-slots", type=int, default=4, help="Slots für den Zeilenabgleich mit Python")
    ap.add_argument("--quick", action="store_true", help="kleine Stichproben")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()

    ref = Path(args.ref).resolve()
    build = Path(args.build).resolve()
    sys.path.insert(0, str(ref))
    sys.path.insert(0, str(ref / "tools"))
    import ftx
    from ftx import decoder, encoder, protocol

    rng = np.random.default_rng(args.seed)
    trials = 4 if args.quick else args.trials
    ok = check_messages(ftx, build, rng, 60 if args.quick else 400, 500 if args.quick else 5000)

    slots = []
    slots += crowded_slots(protocol.FT8, 2 if args.quick else 6, 20, rng)
    slots += sensitivity_slots(encoder, protocol.FT8, [-16, -18, -19, -20, -21], trials, rng)
    slots += sensitivity_slots(encoder, protocol.FT4, [-12, -14, -15, -16], trials, rng)
    slots += noise_slots(protocol.FT8, 2 if args.quick else 8, rng)
    slots += noise_slots(protocol.FT4, 2 if args.quick else 8, rng)

    # /tmp liegt meist im RAM (tmpfs): jede WAV gleich wieder löschen
    work = Path(tempfile.mkdtemp(prefix="ftx-abgleich-"))
    try:
        stats, line_checks, line_bad, t_fast, t_exact, t_py = run_slots(
            slots, work, build, args, decoder)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print()

    print("2. Exakter Weg gegen Python: %d Slots, %d mit abweichender Ausgabe" % (line_checks, line_bad))
    ok = ok and line_bad == 0

    print("3. Trefferquote (textgleich) und Fehlalarme:")
    print("   %-16s %6s   %-16s %-16s" % ("Gruppe", "Sign.", "schnell", "exakt"))
    for group, s in stats.items():
        def cell(k):
            rate = 100.0 * s[k] / s["sent"] if s["sent"] else 0.0
            return "%3d (%3.0f%%) FA %d" % (s[k], rate, s["fa_" + k])
        print("   %-16s %6d   %-16s %-16s" % (group, s["sent"], cell("fast"), cell("exact")))
    n = len(slots)
    print("   Rechenzeit je Slot: schnell %.2f s, exakt %.2f s (%d Fäden)%s"
          % (t_fast / n, t_exact / n, args.threads,
             ", Python %.1f s" % (t_py / line_checks) if line_checks else ""))
    print("\nErgebnis: %s" % ("Übereinstimmung" if ok else "ABWEICHUNGEN, siehe oben"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
