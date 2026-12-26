"""Reglas: qué modo rige y a qué red conviene pasar."""
import time

from . import config

MODES = ("normal", "reunion", "gaming", "descarga")


def current_mode(cfg, state, system, now=None):
    now = now or time.time()
    if state["modo"] != "normal" and now < state["modo_hasta"]:
        return state["modo"]
    return "reunion" if system.mic_in_use() else "normal"


def ranking(cfg, state, mode):
    """Redes en orden de preferencia para este modo."""
    redes = list(cfg["redes"])
    medidas = state["medidas"]
    key = {"descarga": ("bajada", -1), "gaming": ("latencia", 1)}.get(mode)
    if key:
        field, sign = key
        # las no medidas quedan al final, en su orden original
        redes.sort(key=lambda r: (medidas.get(r["nombre"], {}).get(field) is None,
                                  sign * (medidas.get(r["nombre"], {}).get(field) or 0)))
    return redes


def choose(cfg, redes, actual, signals, ssids, blocked=(), medidas=None):
    """Decisión pura: nombre de la red a la que pasar, o None."""
    names = [r["nombre"] for r in redes]
    if actual not in names:
        return None  # otra red o desconectado: no tocar
    pos = names.index(actual)
    signal = lambda n: signals.get(ssids.get(n, n), 0)
    base = signal(actual)
    weak = base < cfg["senal_suficiente"]
    for i, red in enumerate(redes):
        name = red["nombre"]
        if name == actual:
            continue
        if i > pos and not weak:
            break
        s = signal(name)
        if name in blocked or s < max(red.get("senal_minima", 50), 40):
            continue
        if i > pos and s < base + cfg["mejora_minima"]:
            continue
        # más señal no alcanza para dejar una red claramente más rápida que aún funciona
        fast = ((medidas or {}).get(actual, {}).get("bajada") or 0)
        slow = ((medidas or {}).get(name, {}).get("bajada") or 0)
        if i > pos and base >= 35 and fast > slow * 1.5:
            continue
        return name
    return None


def switch(cfg, state, system, mode, log=print):
    """Aplica las reglas una vez, respetando las redes que fallaron hace poco."""
    actual = system.active()
    redes = ranking(cfg, state, mode)
    if not actual or actual not in [r["nombre"] for r in redes]:
        return None
    now = time.time()
    blocked = {n for n, t in state["fallos"].items()
               if now - t < cfg["espera_tras_fallo_min"] * 60}
    saved = system.saved()
    blocked |= {n for n in saved if system.is_open(n)}  # nunca a una red abierta
    target = choose(cfg, redes, actual, system.signals(), saved, blocked, state["medidas"])
    if not target:
        return None
    if system.connect(target):
        log(f"cambio: {actual} -> {target}")
        config.record(state, f"Cambio de {actual} a {target}")
        return target
    state["fallos"][target] = now
    system.connect(actual)
    log(f"falló {target}; se vuelve a {actual}")
    config.record(state, f"No se pudo conectar a {target}")
    return None


def tick(cfg, state, system, log=print):
    """Lo que ejecuta el temporizador."""
    if not cfg["auto"]:
        return None
    mode = current_mode(cfg, state, system)
    if mode != "normal":
        return None  # reunión, juego o descarga: no interrumpir
    actual = system.active()
    pinned = state.get("fijada") or {}
    if actual and pinned.get("nombre") == actual and time.time() < pinned.get("hasta", 0):
        ssid = system.saved().get(actual, actual)
        if system.signals(rescan=False).get(ssid, 0) >= 35:
            return None  # la persona la eligió a mano
    names = [r["nombre"] for r in cfg["redes"]]
    if actual not in names:
        return None
    if actual == names[0]:
        ssid = system.saved().get(actual, actual)
        if system.signals(rescan=False).get(ssid, 0) >= cfg["senal_suficiente"]:
            return None
    if system.traffic_kb() > cfg["trafico_maximo_kb"]:
        return None
    return switch(cfg, state, system, mode, log)


def set_mode(cfg, state, system, mode, log=print):
    if mode not in MODES:
        raise ValueError(f"modo desconocido: {mode}")
    state["modo"] = mode
    state["modo_hasta"] = 0 if mode == "normal" else time.time() + cfg["modo_manual_horas"] * 3600
    # juego y descarga eligen la mejor red una vez, al empezar
    if mode in ("gaming", "descarga") and cfg["auto"]:
        switch(cfg, state, system, mode, log)


def measure_all(cfg, state, system, log=print):
    original = system.active()
    try:
        for red in cfg["redes"]:
            name = red["nombre"]
            if system.is_open(name) or not system.connect(name):
                log(f"{name}: no se midió")
                continue
            down, up, latency = system.measure()
            state["medidas"][name] = {"bajada": down, "subida": up, "latencia": latency,
                                      "hora": time.time()}
            log(f"{name}: {down} / {up} Mbit/s, {latency} ms")
            config.record(state, f"Medición de {name}: baja {down}, sube {up} Mbit/s, {latency} ms")
    finally:
        if original:
            system.connect(original)
    # la preferencia pasa a seguir la velocidad medida
    cfg["redes"] = ranking(cfg, state, "descarga")
    config.save(cfg)
    config.save_state(state)
