# -*- coding: utf-8 -*-
"""Validate ClearSMS rule packs and optionally replay fixtures / an SMS corpus.

Checks (all local, no network, no Android device needed):
  * document schema, id uniqueness, priority type, category vocabulary
  * RuleImporter limits: <=200 rules, <=512-char patterns, no leading wrapper
  * Java-compatible regex compilation (leading global flags only)
  * extract "$N" references an existing capture group
  * optional: XposedSmsCode example fixtures resolve to the expected OTP code
  * optional: a JSONL SMS corpus (address, body) for a category distribution

Usage
-----
  python tools/validate_rules.py
  python tools/validate_rules.py --rules rules/smscode-converted-full.json \
      --examples examples/xposed-cn-examples.jsonl
  python tools/validate_rules.py --rules rules/china-plus-smscode.json \
      --corpus /path/to/sms_dump.jsonl

Exit status: 0 when every document has zero problems and every requested
fixture matched; 1 otherwise.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import clearsms_engine as engine  # noqa: E402


def load_examples(path: str):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def load_corpus(path: str):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def check_examples(compiled, examples):
    failed = []
    for row in examples:
        rule, extracted, _norm = engine.evaluate(compiled, "95555", row.get("body", ""))
        got = extracted.get("otp_code")
        if not rule or rule["action"]["category"] != "otp" or got != str(row.get("expected")):
            failed.append((row, rule, got))
    return failed


def replay_corpus(compiled, corpus):
    results = []
    for row in corpus:
        rule, extracted, _norm = engine.evaluate(compiled, row.get("address", ""), row.get("body", ""))
        results.append({
            "sender": row.get("address", ""),
            "body": row.get("body", ""),
            "category": rule["action"]["category"] if rule else "unmatched",
            "sub": rule["action"].get("sub_category") if rule else None,
            "rule": rule["id"] if rule else None,
            "otp": extracted.get("otp_code"),
        })
    return results


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rules", nargs="+", default=None,
                        help="rule documents (default: every rules/*.json)")
    parser.add_argument("--examples", default=None,
                        help="XposedSmsCode example fixtures (JSONL)")
    parser.add_argument("--corpus", default=None,
                        help="optional SMS corpus JSONL with address/body fields")
    parser.add_argument("--report", default=None, help="write a Markdown report here")
    args = parser.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

    paths = args.rules or sorted(glob.glob(os.path.join(REPO, "rules", "*.json")))
    if not paths:
        print("no rule documents found", file=sys.stderr)
        return 1

    examples = load_examples(args.examples) if args.examples else []
    corpus = load_corpus(args.corpus) if args.corpus else []

    failures = 0
    lines = ["# ClearSMS rule pack validation", ""]
    for path in paths:
        doc = engine.load_document(path)
        problems, warnings, compiled = engine.validate_document(doc)
        name = os.path.basename(path)
        print("%s: rules=%d problems=%d warnings=%d"
              % (name, len(doc.get("rules") or []), len(problems), len(warnings)))
        for problem in problems[:20]:
            print("  PROBLEM:", problem)
        for warning in warnings[:10]:
            print("  WARN:", warning)
        lines += ["## %s" % name, "",
                  "- version: `%s`" % doc.get("version"),
                  "- rules: %d" % len(doc.get("rules") or []),
                  "- problems: %d" % len(problems),
                  "- warnings: %d" % len(warnings)]
        if problems:
            failures += len(problems)
            lines += ["", "### Problems"] + ["- %s" % p for p in problems]

        if examples:
            failed = check_examples(compiled, examples)
            passed = len(examples) - len(failed)
            print("  examples: %d/%d matched" % (passed, len(examples)))
            lines += ["", "- examples matched: %d/%d" % (passed, len(examples))]
            for row, rule, got in failed[:10]:
                lines.append("- FAIL set=`%s` rule=`%s` expected=`%s` got=`%s` rule=%s body=%s"
                             % (row.get("set"), row.get("rule"), row.get("expected"),
                                got, rule["id"] if rule else None, row.get("body", "")[:80]))
            if failed:
                failures += len(failed)

        if corpus:
            results = replay_corpus(compiled, corpus)
            counts = Counter((r["category"], r["sub"]) for r in results)
            print("  corpus: %d messages" % len(results))
            lines += ["", "- corpus messages: %d" % len(results), "", "| category | count |", "|---|---|"]
            for (category, sub), count in sorted(counts.items(), key=lambda kv: -kv[1]):
                lines.append("| %s / %s | %d |" % (category, sub, count))
        lines.append("")

    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        print("report:", args.report)

    print("RESULT:", "PASS" if failures == 0 else "FAIL (%d problems)" % failures)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
