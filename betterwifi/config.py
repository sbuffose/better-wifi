"""Configuración (TOML, editable) y estado (JSON, interno)."""
import contextlib
import json
import os
import sys
import time
import tomllib
from pathlib import Path

DEFAULTS = {
    "auto": True,
    "senal_suficiente": 50,      # en la preferida y sobre esto, no se escanea
    "mejora_minima": 15,         # para bajar a una red menos preferida
    "trafico_maximo_kb": 100,    # con más tráfico que esto, no se cambia
    "espera_tras_fallo_min": 60,
    "modo_manual_horas": 3,
    "pais": "",                  # código de dos letras; vacío = el de la región del wifi
    "redes": [],                 # [{nombre, senal_minima}] en orden de preferencia
}


def _dir(var, fallback):
    if sys.platform == "win32":
        fallback = os.environ.get("APPDATA") or "AppData/Roaming"
    elif sys.platform == "darwin":
        fallback = "Library/Application Support"
    return Path(os.environ.get(var) or Path.home() / fallback) / "better-wifi"


def config_path():
    return _dir("XDG_CONFIG_HOME", ".config") / "config.toml"


def state_path():
    return _dir("XDG_STATE_HOME", ".local/state") / "state.json"


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(path)


def load():
    cfg = dict(DEFAULTS, redes=[])
    if config_path().exists():
        cfg.update(tomllib.loads(config_path().read_text(encoding="utf-8")))
    return cfg


def dumps(cfg):
    # json.dumps produce cadenas, números y booleanos válidos en TOML
    value = lambda v: json.dumps(v, ensure_ascii=False)
    lines = [f"{k} = {value(v)}" for k, v in cfg.items() if k != "redes"]
    for red in cfg.get("redes", []):
        lines += ["", "[[redes]]"] + [f"{k} = {value(v)}" for k, v in red.items()]
    return "\n".join(lines) + "\n"


def save(cfg):
    _write(config_path(), dumps(cfg))


def load_state():
    state = {"modo": "normal", "modo_hasta": 0, "fallos": {}, "medidas": {},
             "confianza": [], "publicas": [], "protegidas": {}, "historial": []}
    with contextlib.suppress(FileNotFoundError, ValueError):
        state.update(json.loads(state_path().read_text(encoding="utf-8")))
    return state


def save_state(state):
    _write(state_path(), json.dumps(state, indent=2, ensure_ascii=False))


def record(state, text):
    state["historial"] = (state["historial"] + [{"hora": time.time(), "texto": text}])[-200:]


@contextlib.contextmanager
def locked():
    """Evita que el temporizador y la interfaz cambien de red a la vez."""
    path = state_path().with_suffix(".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        if sys.platform == "win32":
            import msvcrt
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except OSError:
                    time.sleep(1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield
