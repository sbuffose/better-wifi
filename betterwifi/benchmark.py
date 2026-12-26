"""Qué velocidad es típica en cada país.

Mediana de bajada en internet fijo, Mbit/s. Speedtest Global Index (Ookla), marzo de 2026,
tomada de https://en.wikipedia.org/wiki/List_of_countries_by_Internet_connection_speeds
(revisión 1386021019, CC BY-SA). Son datos fijos: hay que actualizarlos a mano.
"""

SOURCE = "Speedtest (Ookla), marzo de 2026, vía Wikipedia"
COUNTRIES = {
    "AR": ("Argentina", 111.54), "BO": ("Bolivia", 67.01), "BR": ("Brasil", 221.53),
    "CL": ("Chile", 334.99), "CO": ("Colombia", 214.30), "ES": ("España", 277.98),
    "MX": ("México", 104.25), "PE": ("Perú", 258.37), "PY": ("Paraguay", 118.56),
    "US": ("Estados Unidos", 309.80), "UY": ("Uruguay", 181.44),
}


def verdict(down, code):
    """(frase, nivel 0-2) comparando una bajada con lo típico del país; None sin datos."""
    if down is None or code not in COUNTRIES:
        return None
    name, typical = COUNTRIES[code]
    ratio = down / typical
    if ratio >= 1.1:
        return f"Más rápida que lo típico en {name}", 2
    if ratio >= 0.8:
        return f"En el nivel típico de {name}", 2
    if ratio >= 0.4:
        return f"Por debajo de lo típico en {name}", 1
    return f"Muy por debajo de lo típico en {name}", 0
