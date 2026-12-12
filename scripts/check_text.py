#!/usr/bin/env python3
"""
Check the athlete-facing text of plan_events.json before it goes to Intervals.icu.

    python3 scripts/check_text.py                    # data/plan_events.json (Sergey)
    python3 scripts/check_text.py --athlete alima    # athletes/alima/data/plan_events.json
    python3 scripts/check_text.py --athlete alima --file races.json

Rules come from .claude/skills/workout-publish/reference/workout-text.md and style.md.
ERR blocks the push (exit code 1); WARN is shown in the preview for a human decision.
Stdlib only.
"""

import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

STEP_RE = re.compile(r"^(- \S|\d+x\s*$)")
KITCHEN = [
    (re.compile(r"session_template"), "код шаблона библиотеки в тексте"),
    (re.compile(r"\((тренер|атлет),?\s*\d"), "пометка источника вида «(атлет, 06.12)»"),
    (re.compile(r"claude-plan-|external_id"), "служебный id в тексте"),
    (re.compile(r"\b(AE|B|MIT|VO)-?\d+\b"), "код сессии библиотеки (AE-2, B4)"),
]
CAPS_RE = re.compile(r"\b[А-ЯЁ]{3,}\b")
CAPS_OK = {"ОФП"}
JARGON = ["LTHR", "RPE", "RIR", "TSS", "decoupling", "ЧСС"]
CALENDAR_RE = re.compile(r"в календаре", re.IGNORECASE)
TIMES_RE = re.compile(r"\d\s*[×x]\s*\d")
Z2_CONTEXT_RE = re.compile(r"(Z2|пульс|ЧСС)[^\n.]{0,30}?\b(1[0-9]{2})\b|\b(1[0-9]{2})\b[^\n.\d]{0,6}\(Z2\)")
FEMALE_WORDS = re.compile(r"\b(взяла|сделала|бежала|устала|почувствовала|написала|смогла)\b", re.IGNORECASE)
MALE_WORDS = re.compile(r"\b(взял|сделал|устал|почувствовал|написал|смог)\b", re.IGNORECASE)
LONG_LINE = 140
# Зал: упражнения по одному (style.md, 12.12.2026)
GYM_PAIR_RE = re.compile(r"\*\*\s*\d+\s*[abабAB]\b|\b\d+[abабAB]\.|a/b|суперсет|по кругу", re.IGNORECASE)
# Лёгкий день: только потолок по пульсу, темпу или ваттам (style.md, 12.12.2026)
EASY_NAME_RE = re.compile(r"лёгк|легк|восстан|recovery|easy", re.IGNORECASE)
EASY_RANGE_RES = [
    re.compile(r"\b\d{2,3}\s*[-–]\s*\d{2,3}\s*Вт"),
    re.compile(r"(пульс|ЧСС)[^\n.]{0,15}?\b\d{2,3}\s*[-–]\s*\d{2,3}\b", re.IGNORECASE),
    re.compile(r"\d:\d\d\s*[-–]\s*\d:\d\d\s*(/км|на км|мин/км)|темп[^\n.]{0,15}?\d:\d\d\s*[-–]\s*\d:\d\d", re.IGNORECASE),
]
EASY_CAP_RE = re.compile(r"\bдо\s+\d|не выше|не быстрее|потолок", re.IGNORECASE)


def paths(athlete, file_name):
    if athlete:
        base = REPO_ROOT / "athletes" / athlete
        cfg_file = base / "athlete.json"
        cfg = json.loads(cfg_file.read_text()) if cfg_file.exists() else {}
        return base / "data" / (file_name or "plan_events.json"), cfg
    return REPO_ROOT / "data" / (file_name or "plan_events.json"), {"gender": "m"}


def split_text(event):
    """Return (prose lines, step lines). Gym and home workouts have no steps."""
    lines = (event.get("description") or "").split("\n")
    if event.get("type") in ("WeightTraining", "Workout"):
        return lines, []
    for i, line in enumerate(lines):
        if STEP_RE.match(line):
            return lines[:i], lines[i:]
    return lines, []


def check_event(event, cfg):
    out = []
    err = lambda m: out.append(("ERR", m))
    warn = lambda m: out.append(("WARN", m))

    prose, steps = split_text(event)
    text = "\n".join(prose)
    kind = event.get("type")

    for rx, why in KITCHEN:
        if rx.search(text):
            err(why)
    if CALENDAR_RE.search(text):
        warn("«в календаре…» объясняет харнесс; лучше поправить шаги")

    caps = sorted({w for w in CAPS_RE.findall(text) if w not in CAPS_OK})
    if caps:
        err("капс: " + ", ".join(caps))
    jargon = [j for j in JARGON if j in text]
    if jargon:
        warn("термины без слов: " + ", ".join(jargon))

    if kind in ("WeightTraining", "Workout"):
        if TIMES_RE.search(text) and "Как читать карточку" not in text:
            err("запись «N × M» без строки «Как читать карточку»")
        if any(l.startswith("- ") for l in prose):
            err("строка с «- » в зале: парсер примет её за шаг")
        if GYM_PAIR_RE.search(text):
            err("пары 1А/1Б, суперсет или круг в зале: упражнения по одному")

    if EASY_NAME_RE.search(event.get("name", "")):
        if any(rx.search(text) for rx in EASY_RANGE_RES):
            err("диапазон на лёгком дне: только потолок («не выше», «до»), без нижней границы")
        elif not EASY_CAP_RE.search(text):
            warn("лёгкий день без потолка по пульсу, темпу или ваттам")

    # «Зачем»: один заголовок, в конце текста, не больше двух пунктов
    if re.search(r"ЗАЧЕМ|^Зачем:", text, re.MULTILINE):
        err("заголовок «Зачем» не в виде **Зачем**")
    if "**Зачем**" in text:
        tail = text.split("**Зачем**", 1)[1].split("\n")
        next_block = next((i for i, l in enumerate(tail) if re.match(r"^\*\*", l)), None)
        if next_block is not None:
            err("после «Зачем» идут другие блоки: «Зачем» должен быть последним")
        bullets = sum(1 for l in tail[:next_block] if l.startswith("•"))
        if bullets > 2:
            warn(f"в «Зачем» {bullets} пунктов, по формату 1–2")

    cap = cfg.get("z2_max_hr")
    if cap:
        for m in Z2_CONTEXT_RE.finditer(text):
            value = int(m.group(2) or m.group(3))
            if value != cap and abs(value - cap) <= 15:
                err(f"верх Z2 в тексте {value}, в athlete.json {cap}")

    gender = cfg.get("gender")
    if gender == "m" and FEMALE_WORDS.search(text):
        warn("женский род в карточке атлета-мужчины: " + ", ".join(sorted({w.lower() for w in FEMALE_WORDS.findall(text)})))
    if gender == "f" and MALE_WORDS.search(text):
        warn("мужской род в карточке атлетки: " + ", ".join(sorted({w.lower() for w in MALE_WORDS.findall(text)})))

    for l in prose:
        if len(l) > LONG_LINE and not l.startswith("http"):
            warn(f"длинная строка ({len(l)} знаков): {l[:50]}…")
            break

    if any("bpm" in s for s in steps):
        err("bpm в шагах: Intervals их не парсит, нужен % LTHR")
    for i, s in enumerate(steps):
        if re.match(r"^\d+x\s*$", s) and i > 0 and steps[i - 1].strip():
            err(f"повтор «{s.strip()}» без пустой строки перед ним")

    return out


def main():
    ap = argparse.ArgumentParser(description="Check athlete-facing text in plan_events.json")
    ap.add_argument("--athlete", metavar="NAME")
    ap.add_argument("--file", metavar="NAME")
    args = ap.parse_args()

    plan_file, cfg = paths(args.athlete, args.file)
    events = json.loads(plan_file.read_text())

    errors = 0
    for e in events:
        findings = check_event(e, cfg)
        label = f"{(e.get('start_date_local') or '')[:10]} {e.get('name', '')}"
        for level, msg in findings:
            print(f"{level:4} {label}: {msg}")
            errors += level == "ERR"
    print(f"{len(events)} events, {errors} errors · {plan_file.relative_to(REPO_ROOT)}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
