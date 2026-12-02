#!/usr/bin/env python3
"""Print a per-module test summary from Gradle JUnit XML results.

Gradle prints no test counts for Spring Framework's build, so this script
parses */build/test-results/**/TEST-*.xml and prints failed tests with their
traces, one line per skip reason (looked up in the test source, since Gradle
records skips as an empty <skipped/>), and per-module TEST SUMMARY lines.
"""
import glob
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict

LABEL = sys.argv[1] if len(sys.argv) > 1 else "tests"
SKIP_ANNOT = re.compile(
    r"@(Disabled\w*|Ignore|EnabledIf\w*|DisabledIf\w*|EnabledOn\w*|DisabledOn\w*|"
    r"EnabledFor\w*|DisabledFor\w*|IfProfileValue)\b(\([^)]*\))?"
)
ASSUME = re.compile(r"\b(assume(?:True|False|That|NotNull)|Assumptions\.\w+|Assume\.\w+)\s*\(([^;]*?)\)[ \t]*(?:;|\n)")
CLASS_DECL = re.compile(
    r"^(?:@\w+(?:\([^)]*\))?\s+)*(?:(?:public|protected|abstract|final|open|internal|data)\s+)*class\s+\w+",
    re.M,
)
_SOURCES = {}


def find_source(module, classname):
    key = (module, classname)
    if key in _SOURCES:
        return _SOURCES[key]
    outer = classname.split("$")[0]
    rel = outer.replace(".", "/")
    found = None
    for ext in (".java", ".kt", ".groovy"):
        hits = glob.glob(os.path.join(module, "src", "*", "*", rel + ext))
        if not hits:
            hits = glob.glob(os.path.join("*", "src", "*", "*", rel + ext))
        if hits:
            found = hits[0]
            break
    text = None
    if found:
        with open(found, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    _SOURCES[key] = text
    return text


def method_reason(text, method):
    m = re.search(r"\b(?:void|fun)\s+" + re.escape(method) + r"\s*\(", text)
    if not m:
        return None
    start = m.start()
    head = text[max(0, start - 600):start]
    head = head.split(";")[-1].split("}")[-1]
    a = SKIP_ANNOT.findall(head)
    if a:
        return " ".join("@" + n + args for n, args in a)
    body = text[m.end():m.end() + 3000]
    depth, end = 0, len(body)
    for i, ch in enumerate(body):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    s = ASSUME.search(body[:end])
    if s:
        return "%s(%s)" % (s.group(1), " ".join(s.group(2).split())[:160])
    return None


def class_reason(text):
    m = CLASS_DECL.search(text)
    head = text[:m.end()] if m else ""
    a = SKIP_ANNOT.findall(head)
    if a:
        return "class " + " ".join("@" + n + args for n, args in a)
    s = ASSUME.search(text)
    if s:
        return "%s(%s)" % (s.group(1), " ".join(s.group(2).split())[:160])
    return None


def superclass_of(module, classname, text):
    m = CLASS_DECL.search(text)
    if not m:
        return None, None
    header = text[m.end():text.find("{", m.end())]
    e = re.search(r"\bextends\s+([\w.]+)", header) or re.search(r":\s*([\w.]+)\s*\(", header)
    if not e:
        return None, None
    sup = e.group(1)
    pkg = classname.rsplit(".", 1)[0]
    imp = re.search(r"import\s+([\w.]+\." + re.escape(sup) + r")\s*;?\s*$", text, re.M)
    fq = imp.group(1) if imp else (sup if "." in sup else pkg + "." + sup)
    return fq, find_source(module, fq)


def resolve(module, classname, text, method, depth=0):
    if depth > 4 or not text:
        return None
    r = method_reason(text, method) if method else None
    r = r or class_reason(text)
    if r:
        return r
    fq, stext = superclass_of(module, classname, text)
    if not stext:
        return None
    r = resolve(module, fq, stext, method, depth + 1)
    return ("inherited from %s: %s" % (fq.rsplit(".", 1)[-1], r)) if r else None


def skip_reason(module, classname, name, message):
    if message:
        return " ".join(message.split())[:200]
    text = find_source(module, classname)
    if not text:
        return "skipped by JUnit (no source found for reason lookup)"
    method = re.split(r"[\[(\s]", name, 1)[0]
    r = resolve(module, classname, text, method)
    return r or "skipped by JUnit (disabled/aborted; no annotation found in source)"


def main():
    totals = defaultdict(lambda: [0, 0, 0, 0])
    skips = defaultdict(list)
    failures = []
    for path in sorted(glob.glob("**/build/test-results/**/TEST-*.xml", recursive=True)):
        module = path.split(os.sep + "build" + os.sep)[0]
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError as exc:
            print("WARN unparsable %s: %s" % (path, exc))
            continue
        for tc in root.iter("testcase"):
            cls = tc.get("classname", "")
            name = tc.get("name", "")
            t = totals[module]
            t[0] += 1
            fail = tc.find("failure")
            if fail is None:
                fail = tc.find("error")
            skip = tc.find("skipped")
            if fail is not None:
                t[2] += 1
                failures.append((module, cls, name, fail.get("message", ""), fail.text or ""))
            elif skip is not None:
                t[3] += 1
                reason = skip_reason(module, cls, name, skip.get("message", ""))
                skips[(module, cls.rsplit(".", 1)[-1], reason)].append(name)
            else:
                t[1] += 1
    print("=" * 30 + " SEAL TEST REPORT: " + LABEL + " " + "=" * 30)
    for module, cls, name, msg, trace in failures:
        print("FAILED TEST [%s] %s.%s -- %s" % (module, cls, name, msg))
        print("\n".join(trace.splitlines()[:40]))
    for (module, cls, reason), names in sorted(skips.items()):
        shown = ", ".join(names[:6]) + (", ..." if len(names) > 6 else "")
        print("SKIPPED %d x [%s] %s [%s] -- reason: %s" % (len(names), module, cls, shown, reason))
    grand = [0, 0, 0, 0]
    for module in sorted(totals):
        t = totals[module]
        grand = [a + b for a, b in zip(grand, t)]
        print("TEST SUMMARY [%s]: %d tests, %d passed, %d failed, %d skipped" % (module, t[0], t[1], t[2], t[3]))
    print("TEST SUMMARY TOTAL (%s): %d tests, %d passed, %d failed, %d skipped" % (LABEL, *grand))
    if grand[0] == 0:
        print("WARN: no test result XML found")


if __name__ == "__main__":
    main()
