# План — Илья

План дублирует план Алимы: `athletes/alima/context/PLAN.md`.
Отличия — только пульс в описаниях (свой верх Z2 из `athlete.json`).

Каждую неделю после её плана:

1. `python3 scripts/copy_plan.py alima ilya`
2. `python3 scripts/push_plan.py --athlete ilya --dry-run`, затем без `--dry-run`

## Отличия от плана Алимы

- Неделя 49, Ср 02.12: вместо сайклинга лёгкий бег 1 ч (Z2). `copy_plan.py` эту правку затрёт:
  при повторной копии этой недели внести её снова.
