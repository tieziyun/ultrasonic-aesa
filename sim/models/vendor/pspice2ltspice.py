"""Make TI's PSpice transient models readable by LTspice, without changing what they model.

The TI files in orig/ stay exactly as downloaded (see README.md for their ti.com/lit/zip codes). This
script writes one LTspice copy of each next to this file and changes only syntax:

  1. continuation lines ("+ ...") are joined into one logical line (LTspice reads long lines);
  2. in E/G controlled sources with a VALUE expression, braces nested inside the outer { } are removed.
     PSpice treats  VALUE { {MIN(V(a), X*Y)} }  or  {IF(V(a) > {VTH}, ...)}  as one run-time expression;
     LTspice evaluates inner braces once at load time, where V() does not exist ("undefined symbol").
     Parameters such as VTH are readable inside the outer braces without their own.

Every changed line is listed in conversion_log.txt (before and after), so the change can be checked
by eye: only braces move, no number, node or function changes.

  python sim/models/vendor/pspice2ltspice.py
"""

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORIG = HERE / "orig"
VALUE = re.compile(r"\bVALUE\s*=?\s*", re.I)


def logical_lines(text):
    """Join "+" continuation lines onto the last non-blank line (some TI files have stray carriage returns,
    which split into empty lines between a line and its continuation)."""
    out = []
    for line in text.splitlines():
        if line.startswith("+") and out:
            k = len(out) - 1
            while k > 0 and not out[k].strip():
                k -= 1
            out[k] = out[k].rstrip() + " " + line[1:].strip()
        else:
            out.append(line)
    return out


def flatten_value(line):
    """Keep the outermost {...} after VALUE; drop braces nested inside it."""
    m = VALUE.search(line)
    if not m or not re.match(r"\s*[EG]", line, re.I):
        return line
    start = line.find("{", m.end())
    if start < 0:
        return line
    depth, end = 0, None
    for i in range(start, len(line)):
        if line[i] == "{":
            depth += 1
        elif line[i] == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end is None:
        return line
    inner = line[start + 1:end].replace("{", "(").replace("}", ")")
    return line[:start + 1] + inner + line[end:]


def main():
    log = []
    for src in sorted(ORIG.glob("*")):
        if src.suffix.lower() not in (".lib", ".cir", ".sub"):
            continue
        text = src.read_text(encoding="latin-1")
        if text.startswith("\xef\xbb\xbf"):  # UTF-8 byte-order mark (read as latin-1): LTspice takes it as a device
            text = text[3:]
            log += [f"{src.name}:", "  - (UTF-8 byte-order mark at the start of the file)", "  + (removed)"]
        lines = logical_lines(text)
        out = []
        for ln in lines:
            new = flatten_value(ln)
            if new != ln:
                log += [f"{src.name}:", f"  - {ln.strip()}", f"  + {new.strip()}"]
            out.append(new)
        (HERE / src.name).write_text("\n".join(out) + "\n", encoding="latin-1")
        print(f"{src.name}: {sum(1 for a, b in zip(lines, out) if a != b)} lines changed")
    (HERE / "conversion_log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
