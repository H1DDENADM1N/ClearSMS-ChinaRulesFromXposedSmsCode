# -*- coding: utf-8 -*-
"""Convert XposedSmsCode rule sets (smsscode-rules schema) into ClearSMS rule JSON.

Source model (smscode-rules, https://gitlab.com/magisk3171/shared/magisk-smscode-rules):
  codeKeyword      literal that must occur in the body (case-insensitive)
  codeRegex        regex scanned over the whole body; matches are candidates
  rejectedSuffixes candidates followed by a unit (mb/gb/.../元/角/分/块) or a
                   date/time unit (年月日号时点分秒) are discarded
  senderRegex      optional sender filter
  packageNameHint  app hint; has no ClearSMS equivalent and is dropped
  examples[]       body + expectedCode fixtures

Target model (ClearSMS RuleEngine): one body_pattern regex per rule, one capture
group referenced by extract {"otp_code": "$1"}, optional sender_pattern and
body_must_contain / body_must_not_contain.

The conversion encodes "keyword within ~30 chars + code pattern + unit guards"
into a single regex, and emits a second "code before keyword" variant for the
generic keyword rules. Label-anchored source patterns (those with a lookbehind,
or an explicit company) keep their anchor.

Usage
-----
  python tools/convert_smscode_rules.py \
      --source ../XposedSmsCode/smscode/rules/rules \
      --out-dir rules --examples-out examples/xposed-cn-examples.jsonl

Nothing outside --out-dir / --examples-out is written.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import clearsms_engine as engine  # noqa: E402

CREATED_AT = "2026-12-04"
CODE_TOKENS = (r"\d{4,8}", r"[0-9]{4,8}", r"[a-zA-Z0-9]{4,8}")
DEFAULT_SUFFIXES = ["mb", "gb", "kb", "tb", "pb", "byte", "bytes", "元", "角", "分", "块",
                    "年", "月", "日", "号", "时", "点", "點", "秒"]


def wrap_capture(code_rx: str) -> str:
    """Wrap the code token in a capture group without touching lookarounds."""
    best = (-1, None)
    for token in CODE_TOKENS:
        idx = code_rx.rfind(token)
        if idx > best[0]:
            best = (idx, token)
    idx, token = best
    if idx < 0:
        raise ValueError("no code token in %r" % code_rx)
    return code_rx[:idx] + "(" + token + ")" + code_rx[idx + len(token):]


def suffix_guard(suffixes) -> str:
    units = [s for s in suffixes if s]
    alts = "|".join(re.escape(u) for u in sorted(units, key=len, reverse=True))
    # reject an alphanumeric continuation (partial code) or a quantity/date unit
    return "(?!(?:[0-9A-Za-z]|(?:%s)))" % alts


def build_rule(source_rule: dict, set_meta: dict, mode: str, priority: int) -> dict:
    keyword = source_rule["codeKeyword"]
    code_rx = source_rule["codeRegex"]
    cap_rx = wrap_capture(code_rx)
    suffixes = source_rule.get("rejectedSuffixes") or DEFAULT_SUFFIXES
    guard = suffix_guard(suffixes)
    if "(?<=" in code_rx:                    # label already anchored in the source
        body = cap_rx + guard
    elif mode == "after":
        body = "(?i)" + re.escape(keyword) + r"[^0-9A-Za-z\n]{0,30}?" + cap_rx + guard
    else:                                    # code appears before the keyword
        body = "(?i)" + cap_rx + r"[^0-9\n]{0,30}?" + re.escape(keyword)
    rule = {
        "id": "xsc-%s-%s" % (set_meta["slug"], source_rule["id"] + ("" if mode != "before" else "-rev")),
        "name": "[SmsCode] %s %s" % (set_meta["name"], source_rule.get("company") or keyword),
        "priority": priority,
        "match": {
            "body_must_contain": [keyword],
            "body_pattern": body,
        },
        "action": {
            "category": "otp",
            "sub_category": "otp",
            "extract": {"otp_code": "$1"},
            "notification": "otp_popup",
        },
        "contributed_by": "converted from magisk3171/smscode-rules %s" % set_meta["id"],
        "created_at": CREATED_AT,
    }
    if source_rule.get("senderRegex"):
        rule["match"]["sender_pattern"] = source_rule["senderRegex"]
    return rule


def load_sets(source_root: str, locales):
    rules_root = os.path.join(source_root, "rules") if os.path.isdir(os.path.join(source_root, "rules")) else source_root
    sets = []
    for locale in locales:
        base = os.path.join(rules_root, locale)
        if not os.path.isdir(base):
            raise SystemExit("no such rule locale directory: %s" % base)
        for dirpath, _dirs, files in os.walk(base):
            for filename in sorted(files):
                if not filename.endswith(".json"):
                    continue
                path = os.path.join(dirpath, filename)
                with open(path, encoding="utf-8") as fh:
                    doc = json.load(fh)
                rel = os.path.relpath(path, base).replace(os.sep, "-")[:-5]
                sets.append({
                    "id": doc["id"],
                    "name": doc.get("name", doc["id"]),
                    "locale": doc.get("locale", locale),
                    "slug": rel,
                    "path": path,
                    "rules": doc["rules"],
                })
    return sets


def dump(path: str, document: dict) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(document, fh, ensure_ascii=False, indent=2)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", default=os.path.join(REPO, "..", "XposedSmsCode",
                                                         "smscode", "rules", "rules"),
                        help="path to smscode-rules (the checkout root or its rules/ dir)")
    parser.add_argument("--locale", default="cn", help="locale directory to convert (default cn)")
    parser.add_argument("--out-dir", default=os.path.join(REPO, "rules"))
    parser.add_argument("--examples-out", default=os.path.join(REPO, "examples",
                                                               "xposed-cn-examples.jsonl"))
    parser.add_argument("--base", default=os.path.join(REPO, "rules", "china-base.json"),
                        help="optional China classification pack merged into the 'plus' file")
    args = parser.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

    sets = load_sets(args.source, [args.locale])
    total_source = sum(len(s["rules"]) for s in sets)
    specialized, generic = [], []
    for set_meta in sets:
        for source_rule in set_meta["rules"]:
            if "(?<=" in source_rule["codeRegex"] or source_rule.get("company"):
                specialized.append((set_meta, source_rule))
            else:
                generic.append((set_meta, source_rule))

    full, priority = [], 700
    for set_meta, source_rule in specialized:
        full.append(build_rule(source_rule, set_meta, "after", priority))
        priority -= 1
    for set_meta, source_rule in generic:
        full.append(build_rule(source_rule, set_meta, "after", priority))
        priority -= 1
        full.append(build_rule(source_rule, set_meta, "before", priority))
        priority -= 1

    doc_full = {"version": "1.0-smscode", "rules": full}
    doc_recommended = {"version": "1.0-smscode-rec",
                       "rules": [r for r in full if "(?<=" in r["match"]["body_pattern"]]}

    os.makedirs(args.out_dir, exist_ok=True)
    dump(os.path.join(args.out_dir, "smscode-converted-full.json"), doc_full)
    dump(os.path.join(args.out_dir, "smscode-converted-recommended.json"), doc_recommended)

    merged_count = 0
    base_path = args.base
    if base_path and os.path.isfile(base_path) and os.path.abspath(base_path) != os.path.abspath(
            os.path.join(args.out_dir, "china-plus-smscode.json")):
        base_doc = engine.load_document(base_path)
        merged = {"version": "1.0-cn-smscode",
                  "rules": base_doc["rules"] + doc_recommended["rules"]}
        dump(os.path.join(args.out_dir, "china-plus-smscode.json"), merged)
        merged_count = len(merged["rules"])

    examples = []
    for set_meta in sets:
        for source_rule in set_meta["rules"]:
            for example in source_rule.get("examples", []):
                examples.append({
                    "set": set_meta["id"],
                    "rule": source_rule["id"],
                    "body": example["body"],
                    "expected": example["expectedCode"],
                })
    if args.examples_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.examples_out)), exist_ok=True)
        with open(args.examples_out, "w", encoding="utf-8") as fh:
            for row in examples:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    for name, document in (("full", doc_full), ("recommended", doc_recommended)):
        problems, warnings, _compiled = engine.validate_document(document)
        print("%-12s rules=%-4d problems=%d warnings=%d"
              % (name, len(document["rules"]), len(problems), len(warnings)))
        for problem in problems[:10]:
            print("  PROBLEM:", problem)
    if merged_count:
        print("%-12s rules=%d" % ("merged", merged_count))
    print("source: %d sets, %d rules (%d label-anchored, %d generic keywords)"
          % (len(sets), total_source, len(specialized), len(generic)))
    print("examples: %d -> %s" % (len(examples), args.examples_out or "(skipped)"))
    print("output dir: %s" % os.path.abspath(args.out_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
