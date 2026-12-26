"""Redes públicas: detección y protecciones reversibles."""

def reason(cfg, state, system, name):
    """Por qué la red se considera pública, o None."""
    if not name or name in state["confianza"]:
        return None
    if name in state["publicas"]:
        return "la marcaste como pública"
    if system.is_open(name):
        return "no tiene contraseña"
    if name not in [r["nombre"] for r in cfg["redes"]] and system.portal():
        return "pide iniciar sesión en una página"
    return None


def protect(state, system, name):
    """Guarda los valores previos y protege la red. Devuelve lo que se hizo."""
    if name in state["protegidas"]:
        return []
    previous, done = system.protect(name)
    if done:
        state["protegidas"][name] = previous
    if system.firewall_on():
        done.append("El firewall está activo")
    return done


def trust(state, system, name):
    """Marca como confiable y restaura lo que se cambió."""
    system.restore(name, state["protegidas"].pop(name, {}))
    if name in state["publicas"]:
        state["publicas"].remove(name)
    if name not in state["confianza"]:
        state["confianza"].append(name)


def mark_public(state, name):
    if name in state["confianza"]:
        state["confianza"].remove(name)
    if name not in state["publicas"]:
        state["publicas"].append(name)


def check(cfg, state, system):
    """Protege la red actual si es pública; avisa la primera vez."""
    name = system.active()
    why = reason(cfg, state, system, name)
    if why and name not in state["protegidas"]:
        done = protect(state, system, name)
        warning = " El firewall no está activo." if system.firewall_on() is False else ""
        system.notify("Estás en una red pública",
                      f"{name}: {why}. {'. '.join(done)}.{warning}")
    return why
