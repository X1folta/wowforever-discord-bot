"""Vergleicht zwei Goldset-Läufe: Kennzahlen, Rückschritte, Verbesserungen und neue Fälle.

Ohne Argumente die zwei neuesten Läufe in eval/results. Exit-Code 1, wenn ein Fall schlechter wurde.
"""

import json
import sys
from pathlib import Path

RESULTS = Path(__file__).parent / "results"
METRICS = ("all_checks", "route", "recall", "refusal", "contains", "contains_any", "not_contains", "sql", "count",
           "graph_pattern", "graph_faction", "graph_used", "graph_contains", "followup", "previous",
           "latency_avg_s", "cost_total_usd")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def version(run: dict) -> int:
    # Läufe vor der Versionierung gelten als Version 1.
    return run["summary"].get("goldset_version", 1)


def passed(row: dict) -> bool:
    return all(row["checks"].values())


def compare(old: dict, new: dict) -> tuple[list[str], bool]:
    lines = [f"{'Kennzahl':<16}{'vorher':>10}{'jetzt':>10}",
             f"{'goldset_version':<16}{version(old):>10}{version(new):>10}"]
    for key in METRICS:
        before, after = old["summary"].get(key), new["summary"].get(key)
        if before is not None or after is not None:
            lines.append(f"{key:<16}{before if before is not None else '-':>10}{after if after is not None else '-':>10}")
    before = {row["id"]: row for row in old["results"]}
    common = [row for row in new["results"] if row["id"] in before]
    worse = [row for row in common if passed(before[row["id"]]) and not passed(row)]
    better = [row for row in common if not passed(before[row["id"]]) and passed(row)]
    fresh = [row for row in new["results"] if row["id"] not in before]
    lines.append(f"\nGemeinsame Fälle: {len(common)}, bestanden vorher {sum(passed(before[r['id']]) for r in common)}, "
                 f"jetzt {sum(passed(r) for r in common)}")
    for title, rows in (("Rückschritte", worse), ("Verbesserungen", better)):
        lines.append(f"\n{title}: {len(rows)}")
        for row in rows:
            failed = [name for name, ok in row["checks"].items() if not ok] or ["-"]
            lines.append(f"- {row['id']} {row['question']}\n  fehlgeschlagen jetzt: {', '.join(failed)}"
                         f"\n  Antwort: {(row.get('answer') or '').replace(chr(10), ' ')[:300]}")
    if fresh:
        lines.append(f"\nNeue Fälle: {len(fresh)}, davon bestanden {sum(passed(r) for r in fresh)}")
        lines += [f"- {row['id']} nicht bestanden: {row['question']}" for row in fresh if not passed(row)]
    if version(old) != version(new):
        lines.append(f"\nAchtung: Goldset-Version {version(old)} gegen {version(new)}. Geänderte Fälle prüfen "
                     "nach anderen Regeln, ihre Unterschiede sagen nichts über Code oder Modell.")
    return lines, bool(worse)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    paths = [Path(arg) for arg in sys.argv[1:]] or sorted(RESULTS.glob("*.json"))[-2:]
    if len(paths) != 2:
        sys.exit("Zwei Läufe nötig: python eval/compare.py [alt.json neu.json]")
    old_path, new_path = paths
    print(f"Vorher: {old_path.name}\nJetzt:  {new_path.name}\n")
    lines, regressed = compare(load(old_path), load(new_path))
    print("\n".join(lines))
    sys.exit(1 if regressed else 0)


if __name__ == "__main__":
    main()
