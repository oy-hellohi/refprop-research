"""Query a local installation. No document processing or network calls."""
import argparse
import json
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fluid", required=True)
    parser.add_argument("--p-mpa", type=float, required=True, help="absolute MPa")
    parser.add_argument("--h-kj-kg", type=float, required=True)
    parser.add_argument("--ref", default="DEF", choices=["DEF", "NBP", "ASH", "IIR"])
    parser.add_argument("--experimental", action="store_true")
    parser.add_argument("--diameter-m", type=float)
    parser.add_argument("--mass-flux", type=float, help="kg/(m² s)")
    parser.add_argument("--htc", type=float, help="W/(m² K)")
    a = parser.parse_args()
    if not a.experimental and any(x is not None for x in (a.diameter_m, a.mass_flux, a.htc)):
        parser.error("Derived quantities require --experimental")
    from refprop_engine import Engine
    engine = Engine(a.fluid, a.ref)
    result = engine.calculate(a.p_mpa*1e6, a.h_kj_kg*1000, experimental=a.experimental,
                              diameter=a.diameter_m, flux=a.mass_flux, htc=a.htc)
    result.update(fluid=engine.info["fluid"], reference=engine.info["ref"],
                  REFPROP=engine.info["version"], inputs=vars(a))
    print(json.dumps(result, allow_nan=False))
    return 2 if "error" in result else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, AttributeError, ArithmeticError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        sys.exit(1)
