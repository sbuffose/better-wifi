"""Lugar nuevo: qué redes hay alrededor y cómo entrar."""


def networks(scan, saved_ssids):
    """scan: [(señal, ssid, seguridad)]. Una entrada por nombre; abiertas primero."""
    best = {}
    for signal, ssid, security in scan:
        if not ssid or (ssid in best and best[ssid]["senal"] >= signal):
            continue
        kind = ("empresa" if "802.1X" in security
                else "abierta" if security in ("", "--", "OWE") else "clave")
        best[ssid] = {"ssid": ssid, "senal": signal, "tipo": kind, "guardada": ssid in saved_ssids}
    order = {"abierta": 0, "clave": 1, "empresa": 2}
    return sorted(best.values(), key=lambda n: (order[n["tipo"]], -n["senal"]))


def is_new_place(found):
    """Hay redes alrededor y ninguna está guardada."""
    return bool(found) and not any(n["guardada"] for n in found)
