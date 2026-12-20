import mlx_whisper
from typing import List, Dict, Optional

MLX_MODEL_MAP = {
    "tiny": "mlx-community/whisper-tiny-mlx",
    "base": "mlx-community/whisper-base-mlx",
    "small": "mlx-community/whisper-small-mlx",
    "medium": "mlx-community/whisper-medium-mlx",
    "large": "mlx-community/whisper-large-v3-mlx",
    "large-v3": "mlx-community/whisper-large-v3-mlx",
    "large-v3-turbo": "mlx-community/whisper-large-v3-turbo-mlx",
}

DETECT_WINDOWS = 8      # ventanas de 30 s repartidas por el audio para detectar el idioma

# ── frases ───────────────────────────────────────────────────────────────────
# Whisper entrega trozos de unos segundos que muchas veces parten una frase por
# la mitad. Como los cortes del audio solo pueden caer donde empieza un
# segmento, eso obligaba a cortar a mitad de frase. Con los tiempos por palabra
# se rearma la transcripción en frases completas: cada segmento empieza y
# termina en un límite natural (signo de cierre o pausa larga).

SENT_PAUSE = 1.2        # silencio entre palabras que cierra la frase aunque no haya punto (s)
SENT_SOFT_MAX = 12.0    # una frase más larga se parte en su pausa más grande
SENT_HARD_MAX = 20.0    # duración máxima de un segmento
SENT_MIN = 1.0          # frases más cortas que esto se unen a la siguiente (salvo pausa larga)
_ABBREV = {"sr", "sra", "srta", "dr", "dra", "ud", "uds", "vs", "cap", "art", "núm", "no", "mr", "mrs", "st"}
_CLOSERS = "\"'”’»)]"


def _ends_sentence(word: str) -> bool:
    w = word.strip().rstrip(_CLOSERS)
    if not w or w[-1] not in ".?!…":
        return False
    if w[-1] == ".":
        core = w.rstrip(".").lower()
        if len(core) <= 1 or core in _ABBREV:      # iniciales y abreviaturas
            return False
    return True


def sentences_from_words(raw_segments: List[Dict]) -> List[Dict]:
    """Rearma los segmentos de Whisper en frases completas usando los tiempos
    por palabra. Si faltan esos tiempos, devuelve los segmentos tal cual."""
    plain = [{"start_time": s["start"], "end_time": s["end"], "text": s["text"]}
             for s in raw_segments]
    words = []
    for s in raw_segments:
        ws = s.get("words")
        if not ws:
            if s.get("text", "").strip():
                return plain
            continue
        words.extend(w for w in ws if w.get("word", "").strip())
    if not words:
        return plain

    # 1) Frases por signo de cierre o pausa larga
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        if i + 1 == len(words):
            break
        gap = words[i + 1]["start"] - w["end"]
        if gap >= SENT_PAUSE or (_ends_sentence(w["word"]) and w["end"] - cur[0]["start"] >= SENT_MIN):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)

    # 2) Las que quedaron muy largas (Whisper no puso puntos) se parten donde la
    #    persona hizo la pausa más grande: suele ser donde termina la idea.
    def split(g):
        if g[-1]["end"] - g[0]["start"] <= SENT_SOFT_MAX or len(g) < 6:
            return [g]
        t0, t1 = g[0]["start"], g[-1]["end"]
        lo, hi = t0 + (t1 - t0) * 0.2, t0 + (t1 - t0) * 0.8
        best, best_score = None, 0.0
        for k in range(1, len(g)):
            if not lo <= g[k]["start"] <= hi:
                continue
            gap = g[k]["start"] - g[k - 1]["end"]
            score = gap + (0.15 if g[k - 1]["word"].strip()[-1:] in ",;:" else 0.0)
            if score > best_score:
                best, best_score = k, score
        if best is None or best_score < 0.15:
            if t1 - t0 <= SENT_HARD_MAX:
                return [g]
            best = len(g) // 2
        return split(g[:best]) + split(g[best:])

    out = []
    for g in groups:
        for part in split(g):
            out.append({"start_time": float(part[0]["start"]), "end_time": float(part[-1]["end"]),
                        "text": "".join(w["word"] for w in part).strip()})
    return out


class WhisperService:
    def __init__(self, model_name: str = "base"):
        full_name = MLX_MODEL_MAP.get(model_name, model_name)
        self.model_name = full_name
        self.device = "mlx"
        self.language: Optional[str] = None
        print(f"Loading Whisper model: {full_name} (MLX acceleration)")

    def detect_language(self, audio) -> str:
        """Idioma hablado, votando en varias ventanas a lo largo del audio.

        Whisper por sí solo mira únicamente los primeros 30 s. Si el audio empieza
        con silencio o música (muy común en grabaciones de servicios o eventos),
        suele "detectar" inglés y transcribe todo en inglés, inventando frases.
        Aquí se suman las probabilidades de varias ventanas, dando más peso a las
        que tienen una detección clara (las que contienen voz).
        """
        import mlx.core as mx
        from mlx_whisper.audio import (N_FRAMES, N_SAMPLES, SAMPLE_RATE,
                                       log_mel_spectrogram, pad_or_trim)
        from mlx_whisper.transcribe import ModelHolder

        model = ModelHolder.get_model(self.model_name, mx.float16)
        if not model.is_multilingual:
            return "en"
        n = len(audio)
        if n <= N_SAMPLES:
            starts = [0]
        else:
            # Se salta el primer minuto si hay audio de sobra (suele ser intro/música)
            first = SAMPLE_RATE * 60 if n > SAMPLE_RATE * 300 else 0
            span = max(0, n - N_SAMPLES - first)
            k = DETECT_WINDOWS
            starts = [first + span * i // max(1, k - 1) for i in range(k)]

        totals: Dict[str, float] = {}
        for s in starts:
            chunk = audio[s:s + N_SAMPLES]
            mel = log_mel_spectrogram(chunk, n_mels=model.dims.n_mels, padding=0)
            mel = pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)
            _, probs = model.detect_language(mel)
            best = max(probs.values())
            for lang, p in probs.items():
                totals[lang] = totals.get(lang, 0.0) + p * best
        return max(totals, key=totals.get)

    def transcribe_and_segment(self, audio_path: str) -> List[Dict]:
        print(f"Starting transcription for {audio_path}...")
        try:
            from mlx_whisper.audio import load_audio
            audio = load_audio(audio_path)
            self.language = self.detect_language(audio)
            print(f"Detected language: {self.language}")
            result = mlx_whisper.transcribe(
                audio,
                path_or_hf_repo=self.model_name,
                language=self.language,     # transcribir en el idioma original
                task="transcribe",          # nunca traducir
                word_timestamps=True,
                # Evita bucles de frases repetidas y texto inventado en silencios
                condition_on_previous_text=False,
                hallucination_silence_threshold=2.0,
                verbose=False,
            )
            segments = sentences_from_words(result["segments"])
            print(f"Transcription complete: {len(segments)} sentences "
                  f"from {len(result['segments'])} Whisper segments (MLX)")
            return segments
        except Exception as e:
            print(f"An error occurred during transcription: {e}")
            return []
