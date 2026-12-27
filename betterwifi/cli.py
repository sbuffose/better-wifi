import argparse

from . import config, engine, meeting, nearby, public
from .system import MAC, System


def setup(cfg, system, state):
    """Propone las redes guardadas, con contraseña y visibles ahora."""
    visible = system.signals()
    found = [(visible[ssid], name) for name, ssid in system.saved().items()
             if ssid in visible and not system.is_open(name)]
    cfg["redes"] = [{"nombre": n, "senal_minima": 55} for _, n in sorted(found, reverse=True)]
    if MAC:  # sin probar: que no cambie de red sola hasta que la persona lo active
        cfg["auto"] = False


def notify_new_place(state, system):
    """Avisa una vez cuando no hay conexión ni redes conocidas alrededor."""
    new = not system.active() and nearby.is_new_place(
        nearby.networks(system.scan(), set(system.saved().values())))
    if new and not state.get("lugar_avisado"):
        system.notify("Estás en un lugar nuevo",
                      "Abre better-wifi para ver a qué red conectarte.")
    state["lugar_avisado"] = new


def main(argv=None):
    parser = argparse.ArgumentParser(prog="better-wifi")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name, text in [("configurar", "propone tus redes"), ("estado", "muestra la situación"),
                       ("tick", "aplica las reglas una vez"), ("medir", "compara tus redes"),
                       ("interfaz", "abre la app"), ("confiar", "la red actual es de confianza"),
                       ("publica", "la red actual es pública"),
                       ("reunion", "prueba si la red alcanza para una videollamada")]:
        command = sub.add_parser(name, help=text)
        if name == "interfaz":  # la usa el arranque automático; la lee ui.main
            command.add_argument("--oculta", action="store_true", help="solo el ícono en la barra")
    sub.add_parser("modo", help="cambia el modo").add_argument("nombre", choices=engine.MODES)
    args = parser.parse_args(argv)

    if args.cmd == "interfaz":
        from .ui import main as ui
        return ui()

    system = System()
    with config.locked():
        cfg, state = config.load(), config.load_state()
        if args.cmd == "configurar":
            setup(cfg, system, state)
            config.save(cfg)
            print("\n".join(r["nombre"] for r in cfg["redes"]) or "No encontré redes")
        elif args.cmd == "estado":
            print("red:", system.active())
            print("modo:", engine.current_mode(cfg, state, system))
            print("pública:", public.reason(cfg, state, system, system.active()) or "no")
            print("vpn:", system.vpn_status())
            print("redes:", ", ".join(r["nombre"] for r in cfg["redes"]) or "(sin configurar)")
        elif args.cmd == "tick":
            public.check(cfg, state, system)
            notify_new_place(state, system)
            engine.tick(cfg, state, system)
        elif args.cmd == "medir":
            engine.measure_all(cfg, state, system)
        elif args.cmd == "reunion":
            result = state["reunion"] = meeting.check(cfg, state, system)
            print(result["titulo"])
            if result["texto"]:
                print(result["texto"])
        elif args.cmd == "modo":
            engine.set_mode(cfg, state, system, args.nombre)
        elif system.active():
            if args.cmd == "confiar":
                public.trust(state, system, system.active())
            else:
                public.mark_public(state, system.active())
                public.check(cfg, state, system)
        config.save_state(state)
    return 0
