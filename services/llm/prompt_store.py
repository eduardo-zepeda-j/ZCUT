"""Prompts del sistema editables: el valor predeterminado vive en el código
(llm_service.py) y las ediciones del usuario se guardan en un JSON de la
carpeta de soporte de la app. Solo se guardan los prompts modificados.

No importa tkinter ni la interfaz: lo usan tanto los servicios como la pestaña
"Prompt del sistema"."""
import hashlib
import hmac
import json
import os
import string

_REGISTRY = {}   # clave -> dict(nombre, descripcion, default)


def register(key, nombre, descripcion, default):
    _REGISTRY[key] = dict(nombre=nombre, descripcion=descripcion, default=default)
    return default


def keys():
    return list(_REGISTRY)


def info(key):
    return _REGISTRY[key]


def default(key):
    return _REGISTRY[key]["default"]


def _path():
    import providers
    return os.path.join(providers._support_dir(), "prompts.json")


def _load():
    try:
        with open(_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def placeholders(text):
    """Marcadores {nombre} de un texto. Lanza ValueError si hay llaves sueltas."""
    names = set()
    for _, field, spec, conv in string.Formatter().parse(text):
        if field is None:
            continue
        if field == "" or not field.isidentifier():
            raise ValueError(f"marcador no válido: {{{field}}}")
        names.add(field)
    return names


def validate(key, text):
    """(True, "") si el texto se puede formatear con los mismos marcadores que
    el original; si no, (False, explicación en español)."""
    if not text.strip():
        return False, "El prompt no puede estar vacío."
    try:
        needed = placeholders(default(key))
        found = placeholders(text)
    except ValueError as e:
        return False, (f"Hay llaves { '{ }' } mal cerradas o un marcador no válido ({e}). "
                       "Para escribir una llave literal usa {{ o }}.")
    missing, extra = sorted(needed - found), sorted(found - needed)
    if missing:
        return False, "Falta el marcador obligatorio: " + ", ".join("{%s}" % m for m in missing)
    if extra:
        return False, ("Sobra un marcador que no existe: " + ", ".join("{%s}" % m for m in extra)
                       + ". Si quieres una llave literal (por ejemplo en un JSON de ejemplo) "
                       "escríbela doble: {{ y }}.")
    try:
        text.format(**{n: "x" for n in needed})
    except (KeyError, IndexError, ValueError) as e:
        return False, f"El texto no se puede formatear: {e}"
    return True, ""


def get(key):
    """Prompt vigente: el editado si existe y es válido; si no, el predeterminado."""
    saved = _load().get(key)
    if isinstance(saved, str) and validate(key, saved)[0]:
        return saved
    return default(key)


def saved_text(key):
    """Texto guardado por el usuario (None si no hay edición)."""
    saved = _load().get(key)
    return saved if isinstance(saved, str) else None


def is_modified(key):
    s = saved_text(key)
    return s is not None and s != default(key)


def _write(data):
    path = _path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def save(key, text):
    """Valida y guarda. Devuelve (ok, mensaje). Un texto igual al original
    elimina la edición."""
    ok, msg = validate(key, text)
    if not ok:
        return False, msg
    data = _load()
    if text == default(key):
        data.pop(key, None)
    else:
        data[key] = text
    _write(data)
    return True, ""


def reset(key):
    data = _load()
    if data.pop(key, None) is not None:
        _write(data)


# ── código para ajustar los prompts ──────────────────────────────────────────
# Evita que alguien cambie los prompts por accidente o sin permiso desde la
# app. Se define la primera vez que se abre la pestaña. Solo se guarda su
# huella (PBKDF2 con sal), nunca el código.

CODE_MIN = 4
_CODE_ROUNDS = 200_000


def _code_path():
    import providers
    return os.path.join(providers._support_dir(), "prompt_code.json")


def _code_hash(code, salt):
    return hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), salt, _CODE_ROUNDS).hex()


def has_code():
    try:
        with open(_code_path(), encoding="utf-8") as f:
            d = json.load(f)
        return bool(d.get("hash") and d.get("salt"))
    except (OSError, ValueError, AttributeError):
        return False


def set_code(code):
    """Define o cambia el código. Devuelve (ok, mensaje)."""
    if len(code) < CODE_MIN:
        return False, f"El código debe tener al menos {CODE_MIN} caracteres."
    salt = os.urandom(16)
    path = _code_path()
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"salt": salt.hex(), "hash": _code_hash(code, salt)}, f)
    os.replace(path + ".tmp", path)
    return True, ""


def check_code(code):
    try:
        with open(_code_path(), encoding="utf-8") as f:
            d = json.load(f)
        return hmac.compare_digest(_code_hash(code, bytes.fromhex(d["salt"])), d["hash"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
