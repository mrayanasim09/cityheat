"""Plain-text report."""

MISSING = "missing"

LIMITS = """This is surface temperature seen from space, not air temperature.
Clear-sky days only. The interval covers differences between years, not the choice of definition.
A bias shared by all definitions cannot be detected, except by the background check."""


def number(value: float | None, unit: str = " K") -> str:
    return MISSING if value is None else f"{value:+.2f}{unit}"


def format_masks(masks: dict) -> str:
    lines = [f"{'Definition':<34}{'city':>8}{'countryside':>13}"]
    for d in masks["definitions"]:
        cells = [MISSING if d[k] is None else str(d[k]) for k in ("city_cells", "countryside_cells")]
        lines.append(f"{d['label']:<34}{cells[0]:>8}{cells[1]:>13}" + (f"  NOT USED: {d['problem']}" if d["problem"] else ""))
    lines.append(f"Height rule removed {masks['countryside_removed_by_height_pct']:.0f}% of the primary countryside.")
    lines.append(f"Places for the background check: {masks['background_places']}.")
    return "\n".join(lines)


def format_report(results: dict) -> str:
    city = results["city"]
    out = [f"{city['name']}, May-June {city['years'][0]}-{city['years'][1]}", "", format_masks(results["masks"])]
    for satellite, times in results["satellites"].items():
        for time, r in times.items():
            v, b = r["verdict"], r["background"]
            out += ["", f"{satellite}, {time}: {v['text']} ({v['reason']})",
                    f"  Clearly above zero: {v['above']} of {v['counted']}. Clearly below: {v['below']} of {v['counted']}.",
                    f"  Background: {number(b['low'])} to {number(b['high'])}, {b['places']} places, {b['separate']} separate."]
            keeps = r["strict_filter_keeps"]
            out.append("  The strict quality filter keeps " + (MISSING if keeps is None else f"{keeps:.0%} of the city") + ".")
            out.append(f"  Days without an image: {len(r['missing_days'])}.")
            for x in r["results"]:
                text = MISSING if x["value"] is None else f"{number(x['value'])}  [{number(x['low'], '')}, {number(x['high'], '')}]"
                out.append(f"  {x['label']:<34}{text}" + (f"  ({x['problem']})" if x["problem"] else ""))
    if results["claims"]:
        out += ["", "Claims: " + ", ".join(f"{k} {v}" for k, v in results["claims"].items())]
    return "\n".join(out + ["", LIMITS])
