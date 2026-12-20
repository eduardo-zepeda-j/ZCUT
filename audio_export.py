"""Exporta el audio con los cortes aplicados, en el mismo formato que el original.

- Se quitan los tramos marcados para cortar (de inicio del segmento al inicio
  del siguiente conservado) y se unen los tramos que quedan.
- Los cortes se ajustan a las pausas reales del audio (`breathe`): la última
  palabra que se conserva termina completa y queda un poco de aire antes de la
  siguiente, para que la unión no suene atropellada.
- En cada unión se aplica un fundido corto (20 ms) para que no se oigan clics
  al pegar dos partes del audio.
- El archivo nuevo conserva el formato del original: mismo contenedor y códec,
  misma frecuencia de muestreo, canales y profundidad de bits (WAV/FLAC) o
  tasa de bits (MP3/AAC/Opus/WMA). También copia los metadatos y, en MP3/M4A,
  la portada.
"""
import json
import os
import subprocess
import threading
import time

import shutil


def _which(name):
    p = shutil.which(name)
    if p:
        return p
    for d in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"):
        c = os.path.join(d, name)
        if os.path.exists(c):
            return c
    return None

FADE = 0.020          # segundos de fundido en cada unión
MIN_PIECE = 0.05      # tramos conservados más cortos que esto se descartan


class ExportCancelled(Exception):
    pass


# ── tramos ───────────────────────────────────────────────────────────────────

def cut_ranges(segments, is_cut, duration):
    """Tramos a quitar [(inicio, fin)] a partir de los segmentos marcados.
    Cada segmento cortado va de su inicio al inicio del siguiente segmento."""
    out = []
    for i, s in enumerate(segments):
        if not is_cut(s):
            continue
        a = s["start_time"]
        b = segments[i + 1]["start_time"] if i + 1 < len(segments) else duration
        if out and a <= out[-1][1] + 0.01:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def keep_ranges(remove, duration):
    """Complemento de los tramos a quitar dentro de [0, duración]."""
    keep, t = [], 0.0
    for a, b in sorted(remove):
        if a - t > MIN_PIECE:
            keep.append((t, a))
        t = max(t, b)
    if duration - t > MIN_PIECE:
        keep.append((t, duration))
    return keep


# ── aire en los cortes ───────────────────────────────────────────────────────
# Los tiempos de Whisper no coinciden exactamente con las palabras: a veces el
# segmento empieza cuando la palabra anterior aún no termina, y al cortar justo
# ahí se muerde el final de una palabra o las frases quedan pegadas, sin pausa.
# breathe() mueve cada corte a la pausa real más cercana y deja un respiro.

AIR_TAIL = 0.40       # aire que se conserva después de la última palabra (s)
AIR_LEAD = 0.30       # aire que se conserva antes de la palabra siguiente (s)
AIR_REACH = 0.35      # distancia máxima a la que se busca una pausa (s)
AIR_MIN_PAUSE = 0.12  # silencios más cortos no cuentan como pausa (s)
_ENV_HOP = 0.01       # resolución de la envolvente (s)
_ENV_RATE = 8000


def envelope(src):
    """Nivel del audio en dB cada 10 ms (mono), o None si no se pudo leer."""
    import numpy as np
    ffmpeg = _which("ffmpeg")
    if not ffmpeg:
        return None
    r = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-i", src, "-vn", "-ac", "1",
                        "-ar", str(_ENV_RATE), "-f", "s16le", "-"], capture_output=True)
    if r.returncode != 0 or not r.stdout:
        return None
    x = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32)
    hop = int(_ENV_RATE * _ENV_HOP)
    n = len(x) // hop
    if n < 10:
        return None
    rms = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
    rms = np.convolve(rms, np.ones(3, dtype=np.float32) / 3, mode="same")
    return 20 * np.log10(np.maximum(rms, 1.0))


def _pause_threshold(db):
    """Nivel por debajo del cual se considera pausa, o None si el audio no tiene
    pausas distinguibles (música de fondo constante, ruido alto)."""
    import numpy as np
    floor, top = np.percentile(db, 10), np.percentile(db, 95)
    if top - floor < 12:
        return None
    return floor + 0.3 * (top - floor)


def _pause_near(quiet, t):
    """Pausa (inicio, fin) en segundos que contiene a `t` o es la más cercana
    dentro de AIR_REACH; None si no hay."""
    n = len(quiet)
    i = min(max(int(round(t / _ENV_HOP)), 0), n - 1)
    reach = int(AIR_REACH / _ENV_HOP)
    best = None
    j = max(0, i - reach)
    end = min(n, i + reach + 1)
    while j < end:
        if not quiet[j]:
            j += 1
            continue
        a = j
        while a > 0 and quiet[a - 1]:
            a -= 1
        b = j
        while b + 1 < n and quiet[b + 1]:
            b += 1
        if (b - a + 1) * _ENV_HOP >= AIR_MIN_PAUSE:
            dist = 0 if a <= i <= b else min(abs(i - a), abs(i - b))
            if best is None or dist < best[0]:
                best = (dist, a * _ENV_HOP, (b + 1) * _ENV_HOP)
        j = b + 1
    return best[1:] if best else None


def _dip_near(db, t, reach=0.12):
    """Sin pausa cerca: el punto de menor nivel alrededor de `t` (el hueco entre
    dos palabras dichas de corrido), si es claramente más bajo que `t`."""
    import numpy as np
    n = len(db)
    i = min(max(int(round(t / _ENV_HOP)), 1), n - 2)
    r = int(reach / _ENV_HOP)
    lo, hi = max(1, i - r), min(n - 1, i + r + 1)
    k = lo + int(np.argmin(db[lo:hi]))
    return k * _ENV_HOP + _ENV_HOP / 2 if db[k] <= db[i - 1:i + 2].mean() - 6 else t


def breathe(src, remove, duration, env=None):
    """Ajusta los tramos a quitar a las pausas reales del audio, dejando aire.

    En cada corte, lo conservado termina AIR_TAIL después de la última palabra
    y se retoma AIR_LEAD antes de la siguiente (o menos, si la pausa original
    es más corta). Donde no hay una pausa cerca, el corte se mueve al hueco entre palabras
    más próximo, si lo hay.
    Si el audio no se puede analizar, devuelve `remove` sin cambios."""
    if not remove:
        return remove
    try:
        db = env if env is not None else envelope(src)
        thr = _pause_threshold(db) if db is not None else None
    except Exception:
        return remove
    if thr is None:
        return remove
    quiet = db < thr
    out = []
    for a, b in remove:
        na, nb = a, b
        if a > MIN_PIECE:                      # hay audio conservado antes
            p = _pause_near(quiet, a)
            na = min(p[1], p[0] + AIR_TAIL) if p else _dip_near(db, a)
        if b < duration - MIN_PIECE:           # hay audio conservado después
            p = _pause_near(quiet, b)
            nb = max(p[0], p[1] - AIR_LEAD) if p else _dip_near(db, b)
        if nb - na < MIN_PIECE:                # el ajuste se comió el corte: dejarlo
            na, nb = a, b
        if out and na <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], nb))
        else:
            out.append((na, nb))
    return out


# ── formato del original ─────────────────────────────────────────────────────

def probe(path):
    ffprobe = _which("ffprobe")
    if not ffprobe:
        raise RuntimeError("No se encontró ffprobe (instálalo con: brew install ffmpeg)")
    r = subprocess.run([ffprobe, "-v", "error", "-print_format", "json", "-show_format",
                        "-show_streams", path], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("No se pudo leer el formato del audio: " + r.stderr.strip()[:300])
    data = json.loads(r.stdout)
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not audio:
        raise RuntimeError("El archivo no tiene pista de audio.")
    has_cover = any(s.get("codec_type") == "video" and
                    s.get("disposition", {}).get("attached_pic") for s in data.get("streams", []))
    fmt = data.get("format", {})
    br = int(audio.get("bit_rate") or fmt.get("bit_rate") or 0)
    return {
        "codec": audio.get("codec_name", ""),
        "sample_rate": int(audio.get("sample_rate") or 0),
        "channels": int(audio.get("channels") or 0),
        "sample_fmt": audio.get("sample_fmt", ""),
        "bits": int(audio.get("bits_per_raw_sample") or audio.get("bits_per_sample") or 0),
        "bit_rate": br,
        "duration": float(fmt.get("duration") or audio.get("duration") or 0),
        "has_cover": has_cover,
    }


def _nearest_bitrate(bps, options=(64, 96, 112, 128, 160, 192, 224, 256, 320)):
    kbps = bps / 1000 if bps else 192
    return f"{min(options, key=lambda o: abs(o - kbps))}k"


def encoder_args(info, ext):
    """Argumentos de ffmpeg para recodificar igual que el original."""
    ext = ext.lower()
    c = info["codec"]
    a = []
    if ext == ".wav" or c.startswith("pcm_"):
        a = ["-c:a", c if c.startswith("pcm_") else "pcm_s16le"]
    elif ext == ".mp3" or c == "mp3":
        a = ["-c:a", "libmp3lame", "-b:a", _nearest_bitrate(info["bit_rate"])]
    elif ext == ".flac" or c == "flac":
        a = ["-c:a", "flac"]
        if info["sample_fmt"]:
            a += ["-sample_fmt", info["sample_fmt"]]
        if info["bits"] in (16, 24):
            a += ["-bits_per_raw_sample", str(info["bits"])]
    elif c == "aac" or ext in (".m4a", ".aac"):
        a = ["-c:a", "aac", "-b:a", _nearest_bitrate(info["bit_rate"], (64, 96, 128, 160, 192, 256, 320))]
    elif c == "opus" or ext == ".webm":
        a = ["-c:a", "libopus", "-b:a", _nearest_bitrate(info["bit_rate"], (48, 64, 96, 128, 160, 192, 256))]
    elif c == "vorbis" or ext == ".ogg":
        # libvorbis no está en la compilación de Homebrew: codificador interno
        a = ["-c:a", "vorbis", "-strict", "-2"]
    elif c.startswith("wma") or ext == ".wma":
        a = ["-c:a", "wmav2", "-b:a", _nearest_bitrate(info["bit_rate"])]
    else:
        raise RuntimeError(f"Formato no soportado para exportar: {ext} ({c})")
    if info["sample_rate"]:
        a += ["-ar", str(info["sample_rate"])]
    if info["channels"]:
        a += ["-ac", str(info["channels"])]
    return a


# ── exportación ──────────────────────────────────────────────────────────────

def build_filter(keep):
    """atrim de cada tramo + fundido corto en las uniones + concat."""
    parts, labels = [], []
    n = len(keep)
    for i, (a, b) in enumerate(keep):
        f = f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS"
        d = b - a
        fade = min(FADE, d / 4)
        if i > 0:
            f += f",afade=t=in:st=0:d={fade:.3f}"
        if i < n - 1:
            f += f",afade=t=out:st={max(0.0, d - fade):.3f}:d={fade:.3f}"
        parts.append(f + f"[p{i}]")
        labels.append(f"[p{i}]")
    # aresample al final: entrega al codificador cuadros normales (sin esto
    # libmp3lame falla con "inadequate AVFrame plane padding" tras concat).
    if n == 1:
        parts[-1] = parts[-1].replace("[p0]", ",aresample=async=0[out]")
    else:
        parts.append("".join(labels) + f"concat=n={n}:v=0:a=1,aresample=async=0[out]")
    return ";".join(parts)


def export(src, dst, keep, progress=None, cancel=None):
    """Escribe `dst` con solo los tramos `keep`. Devuelve la duración final (s)."""
    if not keep:
        raise RuntimeError("No queda audio después de aplicar los cortes.")
    ffmpeg = _which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("No se encontró ffmpeg (instálalo con: brew install ffmpeg)")
    src_ext = os.path.splitext(src)[1].lower()
    if os.path.splitext(dst)[1].lower() != src_ext:
        dst = os.path.splitext(dst)[0] + src_ext      # nunca cambiar el formato
    if os.path.abspath(dst) == os.path.abspath(src):
        raise RuntimeError("Elige otro nombre: no se puede sobrescribir el audio original.")
    info = probe(src)
    total = sum(b - a for a, b in keep)

    # El filtro va en un archivo: con muchos cortes la línea de comandos sería enorme.
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as tf:
        tf.write(build_filter(keep)); fpath = tf.name
    tmp = dst + ".parcial" + src_ext
    cmd = [ffmpeg, "-y", "-v", "error", "-nostdin", "-i", src,
           "-filter_complex_script", fpath, "-map", "[out]"]
    if info["has_cover"] and src_ext in (".mp3", ".m4a"):
        cmd += ["-map", "0:v?", "-c:v", "copy", "-disposition:v", "attached_pic"]
    cmd += ["-map_metadata", "0"] + encoder_args(info, src_ext)
    if src_ext == ".mp3":
        cmd += ["-id3v2_version", "3", "-write_xing", "1"]
    if src_ext == ".m4a":
        cmd += ["-movflags", "+faststart"]
    cmd += ["-progress", "pipe:1", "-nostats", tmp]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    err = []
    threading.Thread(target=lambda: err.extend(proc.stderr.readlines()), daemon=True).start()
    try:
        for line in proc.stdout:
            if cancel and cancel():
                proc.kill(); proc.wait()
                raise ExportCancelled()
            if line.startswith("out_time_us=") and progress:
                try:
                    done = int(line.split("=", 1)[1]) / 1e6
                    progress(min(1.0, done / max(0.1, total)))
                except ValueError:
                    pass
        proc.wait()
    except ExportCancelled:
        _rm(tmp); _rm(fpath)
        raise
    _rm(fpath)
    if proc.returncode != 0:
        _rm(tmp)
        raise RuntimeError("ffmpeg no pudo exportar el audio:\n" + "".join(err)[-600:])
    os.replace(tmp, dst)
    return dst, probe(dst)["duration"]


def _rm(p):
    try: os.remove(p)
    except OSError: pass
