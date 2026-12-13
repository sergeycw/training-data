#!/usr/bin/env python3
"""
История квалити-сессий из Intervals.icu: прошлые исполнения шаблона и направления, по факту.

Зачем: план недели не должен повторять прошлую квалити без прогрессии. 13.12.2026 в драфт
попал VO2 5x4 @320, повтор 20.11, хотя 01.12 и 10.12 атлет уже делал больше: 20.11 в
Intervals — «Road Cycling» без события календаря, и её не открыли. Этот скрипт находит
такие сессии и по шаблону, и по лапам.

Как определяется тип сессии (первое сработавшее, источник печатается в строке):
1. event  — `session_template: <id>` в описании связанного события календаря
            (paired_event_id) или события того же дня с шаблоном;
2. name   — id шаблона или ключевое слово в названии/описании активности или в названии события;
3. PLAN.md — запись вида «VO2-1 (20.11)» в git-истории PLAN.md атлета;
4. laps   — по device laps: группа лапов icu_groups с наибольшим рабочим временем
            выше 88 % FTP. Так ловятся заезды без структуры и без события.
Домен шаблона берётся из `context/WORKOUT_LIBRARY.md` (`id:` + `domain:`).

Строки PLAN.md с датой сессии ищутся по всей git-истории файла: прошлые недели из
PLAN.md удаляют (feedback_plan_cleanup), а план той недели остаётся в истории.

Примеры:
  python3 scripts/quality_history.py --template B4         # прошлые B4 + 2 последние того же направления
  python3 scripts/quality_history.py --direction vo2       # 2 последние VO2
  python3 scripts/quality_history.py --direction threshold --last 3 --before 2026-12-14
  python3 scripts/quality_history.py --athlete alima --direction threshold
"""

import argparse
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import push_plan as pp  # noqa: E402  — общий клиент Intervals (auth, _api_request)

REPO = pp.REPO_ROOT
B = pp.INTERVALS_BASE_URL

# Направления для правила прогрессии. Порог и sweet spot — одно направление:
# MIT/B8 (91 %) и B2 (91→101 %) прогрессируют друг от друга, их надо видеть вместе.
DIRECTIONS = {
    "vo2": {"vo2max"},
    "threshold": {"threshold", "sweet_spot"},
    "tempo": {"tempo"},
    "anaerobic": {"anaerobic"},
    "race": {"race_specific"},
    "strength": {"strength_endurance"},
}

KEYWORDS = [
    ("vo2max", re.compile(r"vo2|30\s*[\"″/]\s*/?\s*15|40\s*/\s*20|мпк", re.I)),
    ("threshold", re.compile(r"порог|threshold|\bmit\b|ftp", re.I)),
    ("sweet_spot", re.compile(r"sweet|\bsst?\b", re.I)),
]

HARD_PCT = 0.88          # нижняя граница «работы»: sweet spot и выше
MIN_HARD_SEC = 6 * 60    # меньше — это не квалити (опенеры, светофоры, горки)


def load_library():
    lib = REPO / "context" / "WORKOUT_LIBRARY.md"
    domains, cur = {}, None
    for line in lib.read_text().splitlines():
        m = re.match(r"^id:\s*(\S+)", line)
        if m:
            cur = m.group(1)
            continue
        m = re.match(r"^domain:\s*(\S+)", line)
        if m and cur:
            domains[cur] = m.group(1)
            cur = None
    return domains


def direction_of(domain):
    for d, doms in DIRECTIONS.items():
        if domain in doms:
            return d
    return None


def template_in(text, domains):
    if not text:
        return None
    m = re.search(r"session_template:\s*([A-Z0-9]+(?:-[0-9]+)?)", text)
    if m and m.group(1) in domains:
        return m.group(1)
    for tok in re.findall(r"\b([A-Z]{1,3}\d?-\d+|B\d{1,2})\b", text):
        if tok in domains:
            return tok
    return None


def fmt_dur(sec):
    sec = int(sec or 0)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def hard_groups(act):
    """Рабочие группы лапов: ≥88 % FTP и (≥2 повтора или ≥8 мин одним куском)."""
    ftp = act.get("icu_ftp") or 0
    out = []
    for g in act.get("icu_groups") or []:
        w, n, t = g.get("average_watts"), g.get("count") or 1, g.get("moving_time") or 0
        if not ftp or not w or w < HARD_PCT * ftp:
            continue
        if n < 2 and t < 480:
            continue
        out.append(g)
    return sorted(out, key=lambda g: g.get("start_index") or 0)


def domain_from_laps(act):
    groups = hard_groups(act)
    if not groups:
        return None
    total = sum((g.get("count") or 1) * (g.get("moving_time") or 0) for g in groups)
    if total < MIN_HARD_SEC:
        return None
    main = max(groups, key=lambda g: (g.get("count") or 1) * (g.get("moving_time") or 0))
    pct = main["average_watts"] / act["icu_ftp"]
    if pct >= 1.06:
        return "vo2max"
    if pct >= 0.95:
        return "threshold"
    return "sweet_spot"


def work_summary(act):
    ftp = act.get("icu_ftp")
    groups = hard_groups(act)
    if not groups:
        return []
    lines = []
    for g in groups:
        n = g.get("count") or 1
        w = g["average_watts"]
        hr = g.get("average_heartrate")
        hrmax = g.get("max_heartrate")
        s = f"{n}×{fmt_dur(g.get('moving_time'))} @{w} Вт ({round(100 * w / ftp)}% FTP {ftp})"
        if hr:
            s += f", ЧСС ср {hr}" + (f" / макс {hrmax}" if hrmax else "")
        lines.append(s)
    total = sum((g.get("count") or 1) * (g.get("moving_time") or 0) for g in groups)
    lines.append(f"работа ≥88% FTP всего: {fmt_dur(total)}")
    return lines


_plan_log = {}


def plan_lines(plan_path, day):
    """Строки PLAN.md из всей git-истории, где есть дата сессии (DD.MM)."""
    key = str(plan_path)
    if key not in _plan_log:
        try:
            _plan_log[key] = subprocess.run(
                ["git", "-C", str(REPO), "log", "-p", "--format=", "--", str(plan_path.relative_to(REPO))],
                capture_output=True, text=True, check=True).stdout.splitlines()
        except subprocess.CalledProcessError:
            _plan_log[key] = []
    tag = f"{day.day:02d}.{day.month:02d}"
    seen, out = set(), []
    for line in _plan_log[key]:
        if not line.startswith("+") or line.startswith("+++"):
            continue
        text = line[1:].strip()
        if tag not in text or text in seen:
            continue
        seen.add(text)
        out.append(text[:200])
        if len(out) == 3:
            break
    return out


def plan_template(plan_path, day, domains):
    """Шаблон из git-истории PLAN.md по записи вида «VO2-1 (20.11)» — для заездов без события."""
    plan_lines(plan_path, day)  # заполняет кэш лога
    tag = re.escape(f"{day.day:02d}.{day.month:02d}")
    rx = re.compile(r"`?\b([A-Z]{1,3}\d?-\d+|B\d{1,2})\b`?\s*\(" + tag + r"\)")
    for line in _plan_log[str(plan_path)]:
        if not line.startswith("+"):
            continue
        for tok in rx.findall(line):
            if tok in domains:
                return tok
    return None


def classify(act, events_by_id, events_by_day, domains, plan_path):
    """→ (template | None, domain | None, source)."""
    ev = events_by_id.get(act.get("paired_event_id"))
    tpl = template_in(ev.get("description"), domains) if ev else None
    if not tpl:
        for e in events_by_day.get(act["start_date_local"][:10], []):
            same_sport = e.get("type") == act.get("type") or (
                "Ride" in (e.get("type") or "") and "Ride" in (act.get("type") or ""))
            if same_sport:
                tpl = template_in(e.get("description"), domains)
                if tpl:
                    break
    if tpl:
        return tpl, domains.get(tpl), "event"
    text = f"{act.get('name') or ''} {act.get('description') or ''} {(ev or {}).get('name') or ''}"
    tpl = template_in(text, domains)
    if tpl:
        return tpl, domains.get(tpl), "name"
    for dom, rx in KEYWORDS:
        if rx.search(text):
            return None, dom, "name"
    tpl = plan_template(plan_path, date.fromisoformat(act["start_date_local"][:10]), domains)
    if tpl:
        return tpl, domains.get(tpl), "PLAN.md"
    return None, None, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--athlete", help="подопечный из athletes/<имя>/ (по умолчанию Сергей)")
    ap.add_argument("--template", help="session_template, например B4, VO2-1, TH-2")
    ap.add_argument("--direction", choices=sorted(DIRECTIONS), help="направление (по умолчанию — домен шаблона)")
    ap.add_argument("--last", type=int, default=2, help="сколько последних сессий направления (2)")
    ap.add_argument("--days", type=int, default=150, help="глубина поиска в днях (150)")
    ap.add_argument("--before", help="искать строго до этой даты YYYY-MM-DD (по умолчанию завтра)")
    args = ap.parse_args()

    domains = load_library()
    if args.template and args.template not in domains:
        sys.exit(f"❌ шаблона {args.template} нет в context/WORKOUT_LIBRARY.md")
    direction = args.direction or (direction_of(domains[args.template]) if args.template else None)
    if not args.template and not direction:
        sys.exit("❌ нужен --template или --direction")

    before = date.fromisoformat(args.before) if args.before else date.today() + timedelta(days=1)
    oldest = before - timedelta(days=args.days)
    newest = before - timedelta(days=1)
    aid, auth = pp.load_config(args.athlete)
    plan_path = (REPO / "athletes" / args.athlete / "context" / "PLAN.md") if args.athlete else (REPO / "context" / "PLAN.md")

    events = pp._api_request("GET", f"{B}/athlete/{aid}/events?oldest={oldest}&newest={newest}", auth)
    events_by_id = {e["id"]: e for e in events}
    events_by_day = {}
    for e in events:
        events_by_day.setdefault(e["start_date_local"][:10], []).append(e)

    acts = pp._api_request("GET", f"{B}/athlete/{aid}/activities?oldest={oldest}&newest={newest}", auth)
    acts = [a for a in acts if "Ride" in (a.get("type") or "") or "Run" in (a.get("type") or "")]
    acts.sort(key=lambda a: a["start_date_local"], reverse=True)

    same_tpl, same_dir = [], []
    want_tpl = 1  # «прошлый раз того же типа» — одно последнее исполнение шаблона
    for a in acts:
        if len(same_dir) >= args.last and (not args.template or len(same_tpl) >= want_tpl):
            break
        tpl, dom, src = classify(a, events_by_id, events_by_day, domains, plan_path)
        need_laps = dom is None and (a.get("icu_lap_count") or 0) >= 3
        if dom is None and not need_laps:
            continue
        full = pp._api_request("GET", f"{B}/activity/{a['id']}?intervals=true", auth)
        if dom is None:
            dom, src = domain_from_laps(full), "laps"
            if dom is None:
                continue
        full["_tpl"], full["_dom"], full["_src"] = tpl, dom, src
        if args.template and tpl == args.template and len(same_tpl) < want_tpl:
            same_tpl.append(full)
        if direction and direction_of(dom) == direction and len(same_dir) < args.last:
            same_dir.append(full)

    def show(a):
        day = date.fromisoformat(a["start_date_local"][:10])
        ev = events_by_id.get(a.get("paired_event_id"))
        tag = a["_tpl"] or "без шаблона"
        print(f"\n{day.isoformat()}  {a.get('name')}  [{tag} · {a['_dom']} · по {a['_src']}]  {a['id']}")
        if ev:
            print(f"  план: {ev.get('name')}")
        np_, hr = a.get("icu_weighted_avg_watts"), a.get("average_heartrate")
        print(f"  сессия: {fmt_dur(a.get('moving_time'))}, NP {np_ or '—'} Вт, ЧСС ср {hr or '—'}, "
              f"TSS {a.get('icu_training_load') or '—'}, RPE {a.get('icu_rpe') or '—'}, feel {a.get('feel') or '—'}")
        work = work_summary(a)
        if work:
            print("  работа:")
            for w in work:
                print(f"    {w}")
        elif not a.get("icu_ftp") or not a.get("icu_weighted_avg_watts"):
            # Бег или заезд без мощности: печатаем лапы как есть — темп и пульс.
            print("  лапы (нет мощности):")
            for iv in (a.get("icu_intervals") or [])[:15]:
                t, d = iv.get("moving_time") or 0, iv.get("distance") or 0
                pace = f"{fmt_dur(t / (d / 1000))}/км" if d > 50 else "—"
                print(f"    {fmt_dur(t)}, {d / 1000:.2f} км, {pace}, ЧСС ср {iv.get('average_heartrate') or '—'}"
                      f" / макс {iv.get('max_heartrate') or '—'}")
        else:
            print("  работа: лапов ≥88% FTP нет — смотри файл в Intervals")
        msgs = pp._api_request("GET", f"{B}/activity/{a['id']}/messages", auth)
        notes = [(m.get("content") or "").strip() for m in msgs if (m.get("content") or "").strip()]
        if a.get("description"):
            notes.insert(0, a["description"].strip())
        for n in notes:
            print(f"  комментарий: {n[:300]}")
        if not ev or a["_src"] != "event":
            for line in plan_lines(plan_path, day):
                print(f"  PLAN.md: {line}")

    print(f"Поиск {oldest} … {newest}, атлет: {args.athlete or 'sergey'}")
    if args.template:
        print(f"\n=== Прошлые {args.template} ({domains[args.template]}) ===")
        if not same_tpl:
            print(f"  нет за {args.days} дн.")
        for a in same_tpl:
            show(a)
    if direction:
        print(f"\n=== Последние {args.last} направления {direction} ({', '.join(sorted(DIRECTIONS[direction]))}) ===")
        if not same_dir:
            print(f"  нет за {args.days} дн.")
        for a in same_dir:
            show(a)


if __name__ == "__main__":
    main()
