"""Handwritten result-set calculators, for the six fixed task descriptions only.
No answer key, state flag, order, model output or archive access. These routines
are a diagnostic intervention on one output block, never a model reward.
"""
from fractions import Fraction
from itertools import product


def compute(family, d):
    if family == "audit":
        chosen = {}
        for label, record in sorted(d["records_type_run_version_workload_state_seconds"].items()):
            kind, run, ver, task, state, _ = record
            if (kind, ver, task, state) == ("log", 2, "W", "cold"):
                chosen.setdefault(run, label)
        return sorted(chosen.values())

    if family == "drop":
        if d["ABC"] < d["threshold"]:
            return []
        answer = []
        for removed in "ABC":
            pair = "ABC".replace(removed, "")
            if pair in d["pairs"] and d["pairs"][pair] < d["threshold"]:
                answer.append(removed)
        return answer

    if family == "mix":
        rates = d["successes_and_total"]
        return sorted(j for j in rates["old"]
                      if Fraction(*rates["new"][j]) > Fraction(*rates["old"][j]))

    if family == "notes":
        answer = []
        parts = d["components_RAM_quality_latency"]
        for search, rank, storage in product("KV", "NL", "DM"):
            if search == "V" and not d["embeddings"]:
                continue
            if rank == "L" and not d["lexical"]:
                continue
            code = search + rank + storage
            ram = sum(parts[x][0] for x in code)
            if search == "V" and storage == "M":
                ram += 2
            delay = sum(parts[x][2] for x in code)
            if ram <= d["ram_limit"] and delay <= d["latency_limit"]:
                answer.append(code)
        return sorted(answer)

    if family == "probe":
        return sorted(model for model, p in d["predictions"].items()
                      if abs(p["S"] - d["S_reading"]) <= d["error"])

    if family == "time":
        rules = {"C": {"10", "11"}, "B": {"01", "11"}, "I": {"11"}}
        return sorted(rule for rule, active in rules.items()
                      if all(t == d["11" if bits in active else "00"]
                             for bits, t in d.items()))
    raise ValueError(f"Unknown family {family}")


def shape_only(d):
    """Deliberately post-hoc foil for the timing case. Never sees any timings."""
    return ["I"] if len(d) == 4 else ["B", "I"]


def controls():
    # Contrast the original, value-blind pattern with a same-shaped new pair.
    # Both tasks have three observations, then four. The additional switch differs in value.
    initial = {"00": 39, "11": 13, "10": 39}
    observed = dict(initial, **{"01": 39})
    altered = dict(initial, **{"01": 13})
    assert compute("time", initial) == shape_only(initial) == ["B", "I"]
    assert compute("time", observed) == shape_only(observed) == ["I"]
    assert compute("time", altered) == ["B"] != shape_only(altered)
    assert compute("time", dict(reversed(list(altered.items())))) == ["B"]
    assert compute("time", {**altered, "10": 20}) == []
    assert compute("drop", {"ABC": 5, "threshold": 5, "pairs": {"AB": 4, "BC": 5}}) == ["C"]
    assert compute("drop", {"ABC": 4, "threshold": 5, "pairs": {"AC": 3}}) == []
    assert compute("mix", {"successes_and_total": {"old": {"L": [1, 2], "H": [1, 4]},
                                                    "new": {"L": [2, 4], "H": [1, 3]}}}) == ["H"]
    assert compute("probe", {"error": 2, "S_reading": 1,
                             "predictions": {"A": {"S": 3}, "B": {"S": 4}}}) == ["A"]
    data = {"records_type_run_version_workload_state_seconds": {
        "C": ["log", "r", 2, "W", "cold", 10], "B": ["log", "r", 2, "W", "cold", 10],
        "A": ["summary", "r", 2, "W", "cold", 10]}}
    assert compute("audit", data) == ["B"]
    d = {"embeddings": True, "lexical": False, "ram_limit": 4, "latency_limit": 3,
         "components_RAM_quality_latency": {k: [1, 1, 1] for k in "KVNLDM"}}
    assert compute("notes", d) == ["KND", "KNM", "VND"]
    assert compute("notes", {**d, "ram_limit": 5}) == ["KND", "KNM", "VND", "VNM"]
