# -*- coding: utf-8 -*-
"""ClearSMS rule-document validation and RuleEngine emulation (pure Python).

Mirrors app.clearsms.data.rules.RuleEngine, RuleImporter and SenderNormalizer
closely enough to catch schema errors, regex failures and ordering mistakes
before a pack is imported into the app.

Engine semantics reproduced
--------------------------
* rules are evaluated by priority DESC (document order wins on ties)
* match.sender_pattern -> Pattern.find(normalized sender)
* match.body_pattern   -> Pattern.find(raw body)
* match.body_must_contain     -> every substring, case-insensitive
* match.body_must_not_contain -> no substring, case-insensitive
* action.extract {"name": "$N"} -> capture group N of body_pattern
* a rule with an unsupported guards_none entry or an unknown extract type is
  skipped by the app; this module reports both as validation problems instead
  (packs in this repository do not use guards).

Not reproduced: the Android notification side effects, Room persistence and
the app's own sender/region resolution beyond a conservative normalization.
"""

from __future__ import annotations

import json
import re

MAX_RULES_PER_IMPORT = 200
MAX_PATTERN_LENGTH = 512

CATEGORIES = {
    "important", "promotional", "personal", "otp", "spam", "unknown", "informational",
}
SUBCATEGORIES = {
    None, "transaction", "otp", "bill", "bank_alert", "government", "recharge",
    "investment", "delivery", "offer", "scam", "fixed_deposit", "mutual_fund",
    "travel", "appointment", "general",
}
EXTRACT_TYPES = {None, "amount", "date", "merchant", "transaction_type", "text"}

# RuleImporter rejects a pattern whose first token can swallow the whole body.
LEADING_WRAPPER = re.compile(
    r"^(?:\(\?[a-zA-Z]+\))*(?:\.[*+]|\[\\s\\S\][*+]|\[\\S\\s\][*+])"
)

_FLAGS_PREFIX = re.compile(r"^\(\?([a-z]+)\)")


def compile_pattern(pattern: str):
    """Compile a ClearSMS pattern, accepting only a leading global flag group."""
    p = pattern
    flags = 0
    m = _FLAGS_PREFIX.match(p)
    if m:
        for ch in m.group(1):
            if ch == "i":
                flags |= re.I
            elif ch == "s":
                flags |= re.S
            elif ch == "m":
                flags |= re.M
        p = p[m.end():]
    if "(?i)" in p or "(?s)" in p or "(?m)" in p:
        raise re.error("inline flag not at pattern start")
    return re.compile(p, flags)


def compiled_groups(pattern: str) -> int:
    p = pattern
    m = _FLAGS_PREFIX.match(p)
    if m:
        p = p[m.end():]
    return re.compile(p).groups


def normalize_sender(sender: str) -> str:
    """Approximate SenderNormalizer for CN packs (no CN entry in PhoneNumberKey)."""
    s = (sender or "").strip()
    if not s:
        return ""
    digits = re.sub(r"\D", "", s)
    non_ws = len(re.sub(r"\s", "", s))
    if len(digits) >= 7 and len(digits) >= non_ws - 3:
        if s.startswith("+"):
            d = digits
            for cc in ("86", "81", "91", "1", "44", "7"):
                if d.startswith(cc) and len(d) - len(cc) >= 7:
                    return d[len(cc):]
            return d
        return digits
    out = s.upper()
    out = re.sub(r"^[A-Z]{2}-", "", out)
    out = re.sub(r"-[SPTG]$", "", out)
    return out


def load_document(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def validate_document(doc: dict):
    """Return (problems, warnings, compiled).

    compiled entries are (rule, {"sender_pattern": Pattern|None,
    "body_pattern": Pattern|None}, index).
    """
    problems = []
    warnings = []
    rules = doc.get("rules") or []
    if not isinstance(doc.get("version"), str):
        problems.append("document.version must be a string")
    if not isinstance(rules, list) or not rules:
        problems.append("document has no rules")
        rules = [] if not isinstance(rules, list) else rules
    if len(rules) > MAX_RULES_PER_IMPORT:
        problems.append(
            "too many rules: %d > %d (the app rejects the whole import)"
            % (len(rules), MAX_RULES_PER_IMPORT)
        )

    allowed_top = {"id", "name", "priority", "match", "action",
                   "contributed_by", "created_at"}
    allowed_match = {"sender_pattern", "body_pattern", "body_must_contain",
                     "body_must_not_contain", "guards_none"}
    allowed_action = {"category", "sub_category", "extract", "extract_types",
                      "notification"}

    seen = {}
    compiled = []
    for idx, rule in enumerate(rules):
        rid = rule.get("id")
        where = "rule[%d] %r" % (idx, rid)
        if not isinstance(rid, str) or not rid:
            problems.append("%s: id missing" % where)
            continue
        if rid in seen:
            problems.append("%s: duplicate id (also at %r)" % (where, seen[rid]))
        seen[rid] = idx
        extra = set(rule) - allowed_top
        if extra:
            problems.append("%s: unknown top-level keys %s" % (where, sorted(extra)))
        prio = rule.get("priority")
        if not isinstance(prio, int) or isinstance(prio, bool):
            problems.append("%s: priority must be int" % where)

        match = rule.get("match") or {}
        extra = set(match) - allowed_match
        if extra:
            problems.append("%s: unknown match keys %s" % (where, sorted(extra)))
        action = rule.get("action") or {}
        extra = set(action) - allowed_action
        if extra:
            problems.append("%s: unknown action keys %s" % (where, sorted(extra)))

        cat = action.get("category")
        if cat not in CATEGORIES:
            problems.append("%s: bad category %r" % (where, cat))
        if action.get("sub_category") not in SUBCATEGORIES:
            problems.append("%s: bad sub_category %r" % (where, action.get("sub_category")))
        for key, value in (action.get("extract_types") or {}).items():
            if value not in EXTRACT_TYPES - {None}:
                problems.append("%s: bad extract type %r for %r" % (where, value, key))
        if match.get("guards_none"):
            problems.append("%s: guards_none is not supported by this pack" % where)

        patterns = {}
        for field in ("sender_pattern", "body_pattern"):
            pat = match.get(field)
            if pat is None:
                continue
            if not isinstance(pat, str):
                problems.append("%s: %s must be a string" % (where, field))
                continue
            if len(pat) > MAX_PATTERN_LENGTH:
                problems.append("%s: %s is %d chars (>%d)"
                                % (where, field, len(pat), MAX_PATTERN_LENGTH))
            if LEADING_WRAPPER.match(pat):
                problems.append("%s: %s starts with a rejected wrapper" % (where, field))
            try:
                patterns[field] = compile_pattern(pat)
            except re.error as exc:
                problems.append("%s: %s does not compile: %s" % (where, field, exc))

        if not (match.get("sender_pattern") or match.get("body_pattern")
                or match.get("body_must_contain")):
            warnings.append("%s: rule has no positive condition" % where)

        for key, value in (action.get("extract") or {}).items():
            if not re.fullmatch(r"\$\d+", value or ""):
                problems.append("%s: extract %r value %r is not $N" % (where, key, value))
                continue
            group = int(value[1:])
            body_pattern = match.get("body_pattern")
            if not body_pattern:
                problems.append("%s: extract %r needs body_pattern" % (where, key))
            elif group > compiled_groups(body_pattern):
                problems.append("%s: extract %r references $%d but body_pattern has fewer groups"
                                % (where, key, group))
        compiled.append((rule, patterns, idx))

    by_priority = {}
    for rule, _patterns, _idx in compiled:
        by_priority.setdefault(rule.get("priority"), []).append(rule.get("id"))
    for prio, ids in by_priority.items():
        if len(ids) > 1:
            warnings.append("priority %r shared by %s" % (prio, ids))

    return problems, warnings, compiled


def evaluate(compiled, sender: str, body: str):
    """Return (rule, extracted, normalized_sender) for the first matching rule."""
    body = body or ""
    norm = normalize_sender(sender)
    ordered = sorted(compiled, key=lambda entry: -entry[0].get("priority", 0))
    for rule, patterns, _idx in ordered:
        match = rule.get("match") or {}
        action = rule.get("action") or {}
        sender_pattern = patterns.get("sender_pattern")
        if sender_pattern is not None and not sender_pattern.search(norm):
            continue
        body_pattern = patterns.get("body_pattern")
        m = body_pattern.search(body) if body_pattern is not None else None
        if body_pattern is not None and not m:
            continue
        ok = True
        for needle in match.get("body_must_contain") or []:
            if needle.lower() not in body.lower():
                ok = False
                break
        if not ok:
            continue
        for needle in match.get("body_must_not_contain") or []:
            if needle.lower() in body.lower():
                ok = False
                break
        if not ok:
            continue
        extracted = {}
        if m:
            for key, value in (action.get("extract") or {}).items():
                try:
                    extracted[key] = m.group(int(value[1:]))
                except (IndexError, re.error):
                    extracted[key] = None
        return rule, extracted, norm
    return None, {}, norm
