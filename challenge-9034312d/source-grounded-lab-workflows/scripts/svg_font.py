#!/usr/bin/env python3
"""Conservative SVG text font-size and transform measurement for nested figures."""

import math
import re


NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


def local_name(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def declarations(text):
    result = {}
    for item in str(text or "").split(";"):
        name, separator, value = item.partition(":")
        if separator:
            result[name.strip().lower()] = value.strip()
    return result


def css_rules(root):
    rules = []
    for element in root.iter():
        if local_name(element.tag) != "style":
            continue
        text = "".join(element.itertext())
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", text):
            selectors = match.group(1)
            body = declarations(match.group(2))
            for selector in selectors.split(","):
                selector = selector.strip()
                if re.fullmatch(r"(?:[A-Za-z][\w-]*|[#.][\w-]+)", selector):
                    rules.append((selector, body))
    return rules


def normalized_font_name(value):
    name = str(value or "").strip().strip("'\"").rsplit("/", 1)[-1]
    name = re.sub(r"^[A-Z]{6}\+", "", name)
    name = re.sub(r"[-,](?:bolditalic|boldoblique|bold|italic|oblique|regular|roman|book|medium)$", "", name, flags=re.I)
    return re.sub(r"[\s_]+", "", name).casefold()


def parse_font_size(value, label):
    match = re.fullmatch(rf"\s*({NUMBER})\s*(px|pt)?\s*", str(value or ""), flags=re.I)
    if not match:
        raise ValueError(f"{label} has unsupported font-size {value!r}; use explicit px, pt, or user units")
    size = float(match.group(1))
    if not math.isfinite(size) or size <= 0:
        raise ValueError(f"{label} font size must be positive and finite")
    return size * (96 / 72 if str(match.group(2)).lower() == "pt" else 1)


def computed_font_size(element, rules, inherited):
    candidates = []
    element_id = element.get("id", "")
    classes = set(element.get("class", "").split())
    tag = local_name(element.tag)
    for order, (selector, body) in enumerate(rules):
        specificity = 0
        matched = False
        if selector == tag:
            specificity, matched = 1, True
        elif selector.startswith(".") and selector[1:] in classes:
            specificity, matched = 2, True
        elif selector.startswith("#") and selector[1:] == element_id:
            specificity, matched = 3, True
        if matched and "font-size" in body:
            candidates.append((specificity, order, body["font-size"]))
    if element.get("font-size"):
        candidates.append((0, -1, element.get("font-size")))
    if "font-size" in declarations(element.get("style")):
        candidates.append((4, 0, declarations(element.get("style"))["font-size"]))
    if candidates:
        return parse_font_size(max(candidates, key=lambda item: (item[0], item[1]))[2], element_id or tag)
    inline = declarations(element.get("style"))
    shorthand = inline.get("font", element.get("font"))
    if shorthand:
        match = re.search(rf"\b({NUMBER})\s*(px|pt)(?:\s*/[^\s]+)?\s+", shorthand, flags=re.I)
        if match:
            return parse_font_size("".join(match.group(1, 2)), element_id or tag)
        raise ValueError(f"{element_id or tag} has a font shorthand without an explicit px/pt size")
    return inherited


def matrix_min_scale(a, b, c, d):
    frobenius_squared = a * a + b * b + c * c + d * d
    determinant = a * d - b * c
    discriminant = math.sqrt(max(0.0, frobenius_squared * frobenius_squared - 4 * determinant * determinant))
    return math.sqrt(max(0.0, (frobenius_squared - discriminant) / 2))


def transform_scale(value, label):
    scale = 1.0
    for match in re.finditer(r"([A-Za-z]+)\s*\(([^)]*)\)", str(value or "")):
        name = match.group(1).lower()
        values = [float(item) for item in re.findall(NUMBER, match.group(2))]
        if name == "scale" and len(values) in {1, 2}:
            sx, sy = values[0], values[-1]
            scale *= min(abs(sx), abs(sy))
        elif name == "matrix" and len(values) == 6:
            a, b, c, d = values[:4]
            scale *= matrix_min_scale(a, b, c, d)
        elif name in {"translate", "rotate"}:
            continue
        elif name == "skewx" and len(values) == 1:
            scale *= matrix_min_scale(1, 0, math.tan(math.radians(values[0])), 1)
        elif name == "skewy" and len(values) == 1:
            scale *= matrix_min_scale(1, math.tan(math.radians(values[0])), 0, 1)
        else:
            raise ValueError(f"{label} has unsupported transform {match.group(0)!r} for effective-font measurement")
    residue = re.sub(r"([A-Za-z]+)\s*\(([^)]*)\)", "", str(value or "")).strip(" ,\t\r\n")
    if residue:
        raise ValueError(f"{label} has an unparsed transform {residue!r}")
    return scale


def text_font_sizes(root):
    """Return (element_id, effective_user_units) records; fail closed on unknown sizes/transforms."""
    rules = css_rules(root)
    records = []

    def visit(element, inherited_size=None, inherited_scale=1.0):
        label = element.get("id") or local_name(element.tag)
        size = computed_font_size(element, rules, inherited_size)
        scale = inherited_scale * transform_scale(element.get("transform"), label)
        tag = local_name(element.tag)
        if tag == "text":
            if size is None:
                raise ValueError(f"text {label} has no resolvable font-size; declare it explicitly before composition")
            records.append((label, size * scale))
        for child in list(element):
            visit(child, size, scale)

    visit(root)
    return records
