"""Traduce mediciones a lenguaje simple y explica la recomendación."""

BIEN, JUSTO, MAL, SIN_DATO = 2, 1, 0, None


def _level(value, good, ok, lower_is_better=False):
    if value is None:
        return SIN_DATO
    if lower_is_better:
        return BIEN if value <= good else JUSTO if value <= ok else MAL
    return BIEN if value >= good else JUSTO if value >= ok else MAL


def activities(m):
    """[(icono, actividad, nivel)] según la última medición."""
    down, up, lat = m.get("bajada"), m.get("subida"), m.get("latencia")
    calls = [_level(down, 8, 3), _level(lat, 60, 150, True)]
    if up is not None:
        calls.append(_level(up, 5, 1.5))
    calls = SIN_DATO if SIN_DATO in calls else min(calls)
    return [("📹", "Videollamadas", calls),
            ("🎬", "Películas", _level(down, 15, 5)),
            ("🎮", "Juegos", _level(lat, 30, 80, True)),
            ("⬇️", "Descargas", _level(down, 50, 10))]


def stability(loss, latency):
    """Nivel según la pérdida de datos (%) y la demora (ms) de este momento."""
    levels = [_level(loss, 1, 3, True), _level(latency, 60, 150, True)]
    return min((v for v in levels if v is not SIN_DATO), default=SIN_DATO)


def overall(m, signal, enough=50):
    """Nivel general de la conexión; la señal actual puede bajarlo."""
    levels = [level for _, _, level in activities(m or {})]
    if SIN_DATO in levels:
        return SIN_DATO
    # las descargas enormes no hacen "mala" una conexión que sirve para lo demás
    level = min(levels[:3])
    return min(level, JUSTO) if signal < enough else level


def score(m):
    """Puntaje para comparar redes: pesa la velocidad y la demora."""
    if not m or m.get("bajada") is None or m.get("latencia") is None:
        return SIN_DATO
    return (min(m["bajada"], 100) + min(m.get("subida") or 0, 50) / 2
            - min(m["latencia"], 200) / 2)


def recommend(redes, medidas, signals, ssids, current=None):
    """Mejor red medida que ahora se ve con señal suficiente, o None."""
    options = []
    for red in redes:
        name = red["nombre"]
        points = score(medidas.get(name))
        # a la red actual se le pide menos señal que a una a la que habría que pasarse
        minimum = 40 if name == current else red.get("senal_minima", 50)
        if points is not None and signals.get(ssids.get(name, name), 0) >= minimum:
            options.append((points, name))
    return max(options)[1] if options else None


def explain(best, current, medidas):
    """Frases cortas que justifican la recomendación."""
    b, c = medidas.get(best, {}), medidas.get(current, {})
    if best == current:
        return ["De las redes que se ven bien ahora, es la que mejor resultado dio."]
    reasons = []
    if b.get("bajada") and c.get("bajada") and b["bajada"] > c["bajada"] * 1.2:
        reasons.append(f"Baja cosas unas {b['bajada'] / c['bajada']:.0f} veces más rápido."
                       if b["bajada"] >= c["bajada"] * 2 else "Baja cosas algo más rápido.")
    if b.get("latencia") and c.get("latencia") and b["latencia"] < c["latencia"] * 0.8:
        reasons.append("Responde antes: se nota en llamadas y juegos.")
    return reasons or ["Dio un resultado general un poco mejor."]


def compare(other, current):
    """Cómo sería pasar de la red actual a otra: texto y nivel."""
    a, b = score(other), score(current)
    if a is SIN_DATO or b is SIN_DATO:
        return "Sin comparar todavía", SIN_DATO
    margin = max(5, abs(b) * 0.15)
    if a > b + margin:
        return "Sería mejor", BIEN
    if a < b - margin:
        down, now = other.get("bajada"), current.get("bajada")
        times = now / down if down and now else 0
        return (f"Sería unas {times:.0f} veces más lenta" if times >= 2
                else "Sería algo peor"), MAL
    return "Sería parecida", JUSTO
