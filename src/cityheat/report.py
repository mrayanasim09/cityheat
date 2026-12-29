"""Plain-text report."""

from .verdict import INSUFFICIENT, SATELLITES

MISSING = "missing"

LIMITS = """This is surface temperature seen from space on clear days, not air temperature.
NOT DISTINGUISHABLE means "cannot tell", not "no heat island".
About 1 test in 20 is a false alarm."""


def number(value: float | None, unit: str = " K") -> str:
    return MISSING if value is None else f"{value:+.2f}{unit}"


def _result(r: dict) -> str:
    if r["value"] is None:
        return f"{MISSING}  ({r['problem']})"
    return f"{number(r['value'])}  [{number(r['low'], '')}, {number(r['high'], '')}]"


def not_explained(r: dict) -> str:
    """The part of the difference that ordinary countryside does not explain. It leaves out zero exactly when the city stands out."""
    if r["verdict"] == INSUFFICIENT:
        return MISSING
    return f"{number(r['primary']['value'] - r['background']['high'])} to {number(r['primary']['value'] - r['background']['low'])}"


def clear_places(r: dict) -> str:
    total = r["background"]["places"]
    return f"{r['places_conventionally_clear']} of {total} ({r['places_conventionally_clear'] / total:.0%})" if total else MISSING


def format_masks(city: dict, masks: dict) -> str:
    lines = [f"{city['name']}, tile {masks['tile']}", f"{'Areas (1 km cells)':<26}{'city':>8}{'countryside':>13}"]
    for a in masks["areas"]:
        lines.append(f"{a['label']:<26}{a['city_cells']:>8}{a['countryside_cells']:>13}" + (f"  NOT USED: {a['problem']}" if a["problem"] else ""))
    lines.append(f"The height rule removed {masks['countryside_removed_by_height_pct']:.0f}% of the countryside.")
    lines.append(f"Background places: {masks['background_places']}, of which {masks['separate_places']} do not overlap.")
    return "\n".join(lines)


def format_city(result: dict) -> str:
    out = [f"May-June {result['years'][0]}-{result['years'][1]}", format_masks(result["city"], result["masks"])]
    for satellite, times in result["satellites"].items():
        for time, r in times.items():
            b, p = r["background"], r["primary"]
            keeps = r["strict_filter_keeps"]
            out += ["", f"{satellite}, {time}: {r['verdict']} ({r['reason']})",
                    f"  City minus countryside: {number(p['value'])}",
                    f"  Ordinary countryside:   {number(b['low'])} to {number(b['high'])}  ({b['places']} places, {b['separate']} separate)"]
            if b["places"]:
                out.append(f"  Simple test calls {r['places_conventionally_clear']} of these {b['places']} places without a city clearly different")
            if r["verdict"] != INSUFFICIENT:
                out.append(f"  Not explained by ordinary countryside: {not_explained(r)}")
                out.append(f"  Single years outside that range: {r['years_outside_background']} of {sum(v is not None for v in p['years'].values())}")
                out.append("  Simple test, across years only: " + ("clearly different" if r["conventionally_clear"] else "not clearly different")
                           + f"  [{number(p['low'], '')}, {number(p['high'], '')}]")
            if r["sign_changes"]:
                out.append(f"  SIGN CHANGES with: {', '.join(r['sign_changes'])}")
            out.append("  One choice changed at a time:")
            out += [f"    {x['label']:<24}{_result(x)}" for x in r["sensitivity"]]
            out.append(f"  Strict filter keeps {MISSING if keeps is None else f'{keeps:.0%}'} of the city. Its effect: {_result(r['filter_effect'])}")
            out.append(f"  Days without an image: {len(r['missing_days'])}. Impossible pixels dropped: {r['impossible_pixels_dropped']}.")
    return "\n".join(out)


def format_study(results: list[dict], claims: dict | None, by_land: dict | None = None) -> str:
    out = []
    if len(results) > 1:
        out.append(f"{'City':<18}" + "".join(f"{f'{sat} {time}':>30}" for sat in SATELLITES for time in ("day", "night")))
        for r in results:
            cells = [r["satellites"][sat][time] for sat in SATELLITES for time in ("day", "night")]
            out.append(f"{r['city']['name']:<18}" + "".join(f"{number(c['primary']['value'])} {c['verdict']}".rjust(30) for c in cells))
        out.append("\nNot explained by ordinary countryside:")
        for r in results:
            out.append(f"{r['city']['name']:<18}" + "".join(not_explained(r["satellites"][sat][time]).rjust(30) for sat in SATELLITES for time in ("day", "night")))
        out.append("\nPlaces without a city that the simple test calls clearly different:")
        for r in results:
            out.append(f"{r['city']['name']:<18}" + "".join(clear_places(r["satellites"][sat][time]).rjust(30) for sat in SATELLITES for time in ("day", "night")))
        out.append("")
        missing = {f"{sat} {time}": max(len(r["satellites"][sat][time]["missing_days"]) for r in results) for sat in SATELLITES for time in ("day", "night")}
        out.append("Most days without an image in any city: " + ", ".join(f"{k} {n}" for k, n in missing.items()))
    else:
        out.append(format_city(results[0]))
    if claims:
        out.append("")
        for name, claim in claims.items():
            out.append(f"{name}: {claim['state']}  " + ", ".join(f"{k}: {v}" for k, v in claim.items() if k != "state"))
    for group, counts in (by_land or {}).items():
        out += ["", f"Counts for cities with {group} (for information only):"]
        out += [f"  {name}  " + ", ".join(f"{k}: {v}" for k, v in claim.items()) for name, claim in counts.items()]
    return "\n".join(out + ["", LIMITS])
