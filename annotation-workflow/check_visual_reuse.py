"""Read-only preflight for repeated visual labels (JSONL / immutable export).

Heuristic navigation for visual reviewers. No pixel inspection or verdict,
no model calls, no database access, no file changes. Redirect JSON if desired.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys
import unicodedata

FIELDS = ("visualFootprint", "backgroundDependency", "paletteCompatibility",
          "objects", "slots", "role", "relation", "qualityEvidence")
SHARED = {"visualFootprint", "backgroundDependency"}
QUALITY_FLAGS = {"tiny-text", "low-contrast", "blur", "blocked",
                 "visible-clipping", "stretched", "crowded", "blurred"}
UNKNOWN = {"needs-review", "unobservable", "UNREVIEWED"}


def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).split())


def values(d):
    return tuple(sorted(d.get("values", [])))


def files(paths):
    for p in map(Path, paths):
        if p.is_dir():
            pages = p / "pages.jsonl"
            if not pages.is_file():
                raise ValueError(f"export directory has no pages.jsonl: {p}")
            yield pages
            family = p / "families.jsonl"
            if family.is_file():
                yield family
        else:
            if p.suffix.lower() != ".jsonl":
                raise ValueError(f"expected JSONL or export directory: {p}")
            yield p


def read_rows(paths):
    for p in files(paths):
        with p.open(encoding="utf-8-sig") as f:
            for line_no, line in enumerate(f, 1):
                if line.strip():
                    try:
                        row = json.loads(line)
                    except ValueError as e:
                        raise ValueError(f"{p}:{line_no}: {e}") from e
                    if not isinstance(row, dict):
                        raise ValueError(f"{p}:{line_no}: expected JSON object")
                    yield row


def add_group(groups, key, row, field, decision):
    labels = row["labels"]
    page = row["source_page"]
    g = groups.setdefault(key, {"pages": [], "roles": Counter(),
                                  "object_patterns": Counter(),
                                  "reasons": set(), "patterns": set()})
    g["pages"].append(page)
    g["roles"][", ".join(values(labels.get("role", {}))) or "(unknown)"] += 1
    g["object_patterns"][", ".join(values(labels.get("objects", {}))) or "(unknown)"] += 1
    g["reasons"].add(norm(decision.get("reason", "")))
    g["patterns"].add(values(decision))


def categories(row):
    labels = row["labels"]
    page = row.get("source_page")
    unknown = {f for f, d in labels.items() if d.get("status") in UNKNOWN}
    quality_field = "qualityEvidence" if row["kind"] == "page" else "quality"
    quality = set(labels.get(quality_field, {}).get("values", [])) & QUALITY_FLAGS
    context = unknown & {"audience", "scene"} if page is None else set()
    critical = unknown - context - {quality_field}
    out = {}
    if critical:
        out["semantic-review"] = sorted(critical)
    if context:
        out["context-unknown"] = sorted(context)
    if quality:
        out["quality-hint"] = sorted(quality)
    if quality_field in unknown:
        out["quality-unresolved"] = [quality_field]
    for marker, category in (("NUMERIC-CHECK", "numeric-review"),
                             ("NON-CANDIDATE", "candidate-exclusion-review")):
        parts = [f"{f}: {d.get('reason', '')}" for f, d in labels.items()
                 if re.search(r"\b" + re.escape(marker) + r"\b",
                              d.get("reason", ""), re.I | re.ASCII)]
        if parts:
            out[category] = parts
    return out


def finalize_groups(groups, source_info, min_repeat):
    matches = []
    for (src, field, mode, val, reason), g in groups.items():
        n = len(g["pages"])
        if n < min_repeat:
            continue
        if mode == "same-values" and len(g["reasons"]) == 1:
            continue
        if mode == "shared-tag" and len(g["patterns"]) < 2:
            continue
        varied = len(g["roles"]) > 1 or len(g["object_patterns"]) > 1
        priority = ("inspect-first" if mode == "same-reason-values" and varied
                    and field in SHARED else "review-pattern")
        cue = ("Same description despite different roles or visible-object labels: "
               "inspect EACH claimed page, not only a representative page."
               if priority == "inspect-first" else
               "Repeated annotation or shared tag. Legitimate recurring design may "
               "explain it; compare each page to its own image.")
        matches.append(dict(source_sha256=src, resource_id=source_info[src]["resource_id"],
                            field=field, mode=mode, values=list(val), reason=reason or None,
                            count=n, source_pages=sorted(g["pages"]),
                            role_patterns=dict(g["roles"]),
                            object_patterns=dict(g["object_patterns"]),
                            distinct_reasons=len(g["reasons"]), distinct_value_patterns=len(g["patterns"]),
                            priority=priority, cue=cue))
    # The exact same page set supporting a repeated background assertion and a
    # shared footprint tag can be reviewed together. This is still only a cue.
    background_sets = {tuple(g["source_pages"]) for g in matches
                       if g["field"] == "backgroundDependency"
                       and g["priority"] == "inspect-first"}
    for g in matches:
        if (g["field"] == "visualFootprint" and g["mode"] == "shared-tag"
                and tuple(g["source_pages"]) in background_sets):
            g["priority"] = "inspect-first"
            g["cue"] = ("This footprint tag covers the same pages as a high-priority "
                        "repeated background description. Inspect both fields for "
                        "each true page; shared layout may be legitimate.")
    return matches


def report(rows, min_repeat=3):
    source_info = defaultdict(lambda: {"pages": 0, "families": 0})
    groups, items, seen, totals = {}, [], set(), Counter()
    active_source, finished_sources, matches = None, set(), []
    for row in rows:
        src, rid = row.get("source_sha256"), row.get("resource_id")
        kind, page = row.get("kind"), row.get("source_page")
        if (not isinstance(src, str) or not src or not isinstance(rid, str) or not rid
                or kind not in ("page", "family") or not isinstance(row.get("labels"), dict)
                or (kind == "page" and (type(page) is not int or page < 1))
                or (kind == "family" and page is not None)):
            raise ValueError("input row lacks source/resource/kind/page/labels identity")
        key = (src, page)
        if key in seen:
            raise ValueError(f"duplicate source/page in selected inputs: {src} {page}")
        seen.add(key)
        info = source_info[src]
        if info.get("resource_id", rid) != rid:
            raise ValueError(f"conflicting resource IDs for source: {src}")
        info["resource_id"] = rid
        info["pages" if kind == "page" else "families"] += 1
        for field, d in row["labels"].items():
            if (not isinstance(d, dict) or not isinstance(d.get("reason"), str)
                    or not isinstance(d.get("values"), list)
                    or not all(isinstance(v, str) for v in d["values"])):
                raise ValueError(f"invalid decision format: {src}:{page} {field}")
        cats = categories(row)
        if cats:
            for cat in cats:
                totals[cat] += 1
            items.append(dict(source_sha256=src, resource_id=rid, source_page=page,
                              staged_row_sha256=row.get("staged_row_sha256"),
                              categories=cats))
        if kind != "page":
            continue
        # Official exports order pages by source SHA. Only keep group
        # accumulators for one source at a time (arbitrary interleaving is
        # rejected instead of silently missing a duplicate pattern).
        if src != active_source:
            if active_source is not None:
                matches.extend(finalize_groups(groups, source_info, min_repeat))
                finished_sources.add(active_source)
                groups = {}
            if src in finished_sources:
                raise ValueError("noncontiguous source pages; group draft inputs by source "
                                 f"before running: {src}")
            active_source = src
        for field in FIELDS:
            d = row["labels"].get(field)
            if not d or not d["values"] or d.get("status") not in ("observed", "inferred"):
                continue
            val, reason = values(d), norm(d["reason"])
            if reason:
                add_group(groups, (src, field, "same-reason-values", val, reason),
                          row, field, d)
            if field in SHARED:
                # Whole value patterns and individual reusable tags: useful even
                # when reasons differ. These signals intentionally have low weight.
                add_group(groups, (src, field, "same-values", val, ""),
                          row, field, d)
                for v in set(val):
                    add_group(groups, (src, field, "shared-tag", (v,), ""),
                              row, field, d)
    if active_source is not None:
        matches.extend(finalize_groups(groups, source_info, min_repeat))
    matches.sort(key=lambda g: (g["priority"] != "inspect-first", -g["count"],
                                g["source_sha256"], g["field"], g["mode"],
                                g["values"], g["reason"] or ""))
    return {
        "scope": "visual-review hints only; not image verification or production approval",
        "min_repeat": min_repeat,
        "source_count": len(source_info),
        "page_rows": sum(s["pages"] for s in source_info.values()),
        "family_rows": sum(s["families"] for s in source_info.values()),
        "sources": [{"source_sha256": s, **source_info[s]} for s in sorted(source_info)],
        "groups_by_priority": dict(Counter(g["priority"] for g in matches)),
        "groups_by_mode": dict(Counter(g["mode"] for g in matches)),
        "category_counts": dict(totals),
        "reuse_groups": matches,
        "review_items": items,
        "auto_rejected_rows": 0,
    }


def self_test():
    def dec(vals, reason, status="observed"):
        return {"status": status, "values": vals, "reason": reason}
    rr = []
    for p, role, obj, footprint in (
        (1, "content", "visible-text", ["top-title", "grid"]),
        (2, "process", "diagram-like", ["grid", "top-title"]),
        (3, "content", "photo-like", ["top-title", "left-image"]),
        (4, "cover", "photo-like", ["centered"])):
        rr.append({"kind": "page", "source_sha256": "fixture",
                   "resource_id": "fixture", "source_page": p, "labels": {
                       "role": dec([role], "role", "inferred"),
                       "objects": dec([obj], "object"),
                       "backgroundDependency": dec(["plain-appearance"], "white top" if p < 4 else "other"),
                       "visualFootprint": dec(footprint, f"arrangement {p}"),
                       "qualityEvidence": dec(["tiny-text"], "NUMERIC-CHECK: unclear sample" if p == 1 else "small text")}})
    rr[1]["labels"]["relation"] = dec([], "unresolved", "needs-review")
    rr[3]["labels"]["role"] = dec(["other"], "NON-CANDIDATE: example", "inferred")
    r = report(rr, 3)
    assert r["page_rows"] == 4 and r["source_count"] == 1
    exact = [g for g in r["reuse_groups"] if g["field"] == "backgroundDependency"
             and g["mode"] == "same-reason-values"]
    assert len(exact) == 1 and exact[0]["source_pages"] == [1, 2, 3]
    assert exact[0]["priority"] == "inspect-first"
    tag = [g for g in r["reuse_groups"] if g["field"] == "visualFootprint"
           and g["mode"] == "shared-tag" and g["values"] == ["top-title"]]
    assert len(tag) == 1 and tag[0]["source_pages"] == [1, 2, 3]
    assert tag[0]["priority"] == "inspect-first"
    assert r["category_counts"] == {"quality-hint": 4, "numeric-review": 1,
                                    "semantic-review": 1, "candidate-exclusion-review": 1}
    assert r["auto_rejected_rows"] == 0
    try:
        report([rr[0], rr[0]], 2)
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate page must be rejected")
    return {"self_test": "passed", "cases": ["exact reuse with heterogeneous content",
             "shared tag across different reasons", "quality vs semantic/numeric/exclusion",
             "duplicate identity", "no automatic semantic rejection"]}


def print_text(result, limit):
    print(f"Sources={result['source_count']} pages={result['page_rows']} "
          f"families={result['family_rows']}; visual hints only")
    print("Groups:", result["groups_by_priority"], result["groups_by_mode"])
    print("Review categories:", result["category_counts"])
    for g in result["reuse_groups"][:limit]:
        print(f"{g['priority']} Q{g['resource_id'][:10].upper()} "
              f"{g['field']} [{g['mode']}] ({g['count']}) "
              f"{g['values']} pages={g['source_pages']}")
        if g["reason"]:
            print("  reason:", g["reason"])
        print("  roles:", g["role_patterns"])
        print("  object patterns:", g["object_patterns"])
    if len(result["reuse_groups"]) > limit:
        print(f"{len(result['reuse_groups']) - limit} further groups; use --format json for the full report.")
    print("No semantic verdict or automatic candidate exclusion; inspect the true page images.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", nargs="*", help="export directory or draft JSONL file(s); pages grouped by source")
    p.add_argument("--min-repeat", type=int, default=3)
    p.add_argument("--format", choices=("text", "json"), default="text")
    p.add_argument("--limit", type=int, default=20, help="text display limit only; JSON includes all groups/items")
    p.add_argument("--self-test", action="store_true", help="in-memory synthetic contract check")
    a = p.parse_args()
    if a.self_test:
        if a.inputs:
            p.error("--self-test does not read inputs")
        print(json.dumps(self_test(), ensure_ascii=False))
        return 0
    if not a.inputs or a.min_repeat < 2 or a.limit < 0:
        p.error("provide JSONL/export path(s), min-repeat >= 2 and limit >= 0")
    try:
        result = report(read_rows(a.inputs), a.min_repeat)
    except (OSError, ValueError, TypeError, KeyError) as e:
        print("INPUT ERROR:", e, file=sys.stderr)
        return 2
    if a.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_text(result, a.limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
