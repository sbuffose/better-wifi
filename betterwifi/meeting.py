"""Reuniones: chequeo antes de empezar y aviso si la red se degrada durante la llamada.

Nunca cambia de red: solo informa y sugiere.
"""
import time

from . import config, rating

EVERY = 15            # segundos entre controles durante la llamada
WINDOW, BAD = 4, 3    # avisa con 3 controles malos de los últimos 4 (cerca de un minuto)
COOLDOWN = 600        # y como mucho una vez cada 10 minutos


def level(m, loss=None):
    """Nivel para videollamadas; la pérdida de datos puede bajarlo."""
    base = next(n for _, name, n in rating.activities(m) if name == "Videollamadas")
    if loss is None or base is rating.SIN_DATO:
        return base
    return min(base, rating.stability(loss, m.get("latencia")))


def problems(loss, latency):
    """Frases simples sobre lo que anda mal ahora."""
    found = []
    if loss is not None and loss > 1:
        found.append(f"Se pierde el {loss:.0f}% de los datos.")
    if latency is not None and latency > 60:
        found.append(f"Responde lento ({latency:.0f} ms).")
    return found


def alternative(cfg, state, system, current, now_level, rescan=True):
    """Red guardada, visible y con clave que la última vez sirvió más para llamadas, o None."""
    signals, saved = system.signals(rescan=rescan), system.saved()
    options = []
    for red in cfg["redes"]:
        name = red["nombre"]
        m = state["medidas"].get(name, {})
        value = level(m)
        if (name == current or name not in saved or value is rating.SIN_DATO
                or value <= now_level or system.is_open(name)
                or signals.get(saved[name], 0) < max(red.get("senal_minima", 50), 40)):
            continue
        options.append((value, rating.score(m), name))
    return max(options)[2] if options else None


def check(cfg, state, system):
    """Prueba la red actual y devuelve {red, nivel, titulo, texto, hora}."""
    name = system.active()
    result = {"red": name, "hora": time.time()}
    if not name:
        return dict(result, nivel=rating.MAL, titulo="No hay wifi",
                    texto="Conéctate a una red antes de la reunión.")
    in_call = system.mic_in_use()
    loss, latency = system.quality()
    if loss == 100:
        loss = None  # hay redes que bloquean ping: que decida la prueba de velocidad
    m = dict(state["medidas"].get(name, {}), latencia=latency)
    if not in_call:  # en plena llamada, la prueba de velocidad le quitaría ancho de banda
        m["bajada"], m["subida"] = system.speeds()
        if None not in (m["bajada"], m["subida"], latency):
            state["medidas"][name] = dict(m, hora=time.time())
    if not in_call and m["bajada"] is None and m["subida"] is None:
        value, title, reasons = rating.MAL, "Esta red no tiene internet", []
    else:
        value = level(m, loss)
        now_level = rating.stability(loss, latency)
        if value is rating.SIN_DATO and in_call and now_level in (rating.MAL, rating.JUSTO):
            value = now_level  # nunca se midió la velocidad, pero ya se ve que falla
        title = {rating.BIEN: "Lista para la reunión, con video en HD",
                 rating.JUSTO: "Alcanza para la reunión, pero justo",
                 rating.MAL: "Esta red no alcanza para una videollamada",
                 rating.SIN_DATO: "No pude probar bien esta red"}[value]
        reasons = problems(loss, latency)
        if value is not rating.SIN_DATO and (m.get("subida") or 99) < 5:
            reasons.append(f"Sube poco ({m['subida']:g} Mbit/s): te verán con menos calidad.")
        if value is not rating.SIN_DATO and (m.get("bajada") or 99) < 8:
            reasons.append(f"Baja poco ({m['bajada']:g} Mbit/s): verás peor a los demás.")
    if value in (rating.MAL, rating.JUSTO):
        other = alternative(cfg, state, system, name, value, rescan=not in_call)
        reasons.append(f"Te conviene pasar a {other}: dio mejor resultado la última vez." if other
                       else "No veo otra red tuya que haya dado mejor resultado.")
    result.update(nivel=value, titulo=title, texto=" ".join(reasons))
    config.record(state, f"Chequeo de reunión en {name}: {title}")
    return result


class Watch:
    """Controla la red mientras hay una llamada (micrófono en uso)."""

    def __init__(self, system):
        self.system, self.alerted = system, -COOLDOWN
        self.reset(None)

    def reset(self, name):
        self.name, self.samples, self.answered = name, [], False

    def step(self, now=None):
        """Un control. Devuelve (pérdida, demora) si hay que avisar, o None."""
        now = time.monotonic() if now is None else now
        name = self.system.active() if self.system.mic_in_use() else None
        if name != self.name:
            self.reset(name)
        if not name:
            return None
        loss, latency = self.system.quality()
        if loss is None:
            return None
        self.answered |= loss < 100
        if not self.answered:
            return None  # esta red nunca respondió: probablemente bloquea ping
        self.samples = (self.samples + [(loss, latency)])[-WINDOW:]
        bad = [s for s in self.samples if rating.stability(*s) == rating.MAL]
        if len(bad) < BAD or now - self.alerted < COOLDOWN:
            return None
        self.alerted = now
        delays = [d for _, d in bad if d is not None]
        return (sum(x for x, _ in bad) / len(bad),
                sum(delays) / len(delays) if delays else None)


def warn(cfg, state, system, name, loss, latency):
    """Notifica la degradación y la anota en el historial."""
    text = " ".join(problems(loss, latency))
    other = alternative(cfg, state, system, name, rating.MAL, rescan=False)
    tip = (f"Puedes pasar a {other}, con un corte breve." if other
           else "Acércate al router o apaga tu cámara para aliviar la red.")
    system.notify("Tu red está fallando en la reunión", f"{text} {tip}")
    config.record(state, f"Aviso en reunión, {name}: {text}")
