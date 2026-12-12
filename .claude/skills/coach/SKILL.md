---
name: coach
description: "AI cycling coach for training analysis and planning. TRIGGER when: user asks about today's workout, training readiness, recovery status, weekly plan, post-workout analysis, interval compliance, FTP progress, CTL/ATL/TSB, deload, periodization, training zones, or any cycling training question. Also trigger when user shares workout results or asks 'как прошла тренировка', 'что сегодня делать', 'readiness', 'план на неделю'. Also trigger PROACTIVELY at conversation start to check for quality sessions in last 48h without RPE feedback logged. DO NOT TRIGGER for: code changes to sync.py, JSON schema questions, GitHub Actions debugging. Writing and pushing calendar events, workout texts, copying a plan to Ilya → workout-publish."
---

# AI Endurance Coach — Workflow

## Какой атлет

По умолчанию — Сергей (вело), весь workflow ниже про него. Запрос про **Алиму** (трейл-ультра) — работать только с `athletes/alima/`; про **Илью** — `athletes/ilya/` (карта — `CLAUDE.md` → «Атлеты»). Check-in ниже — только для Сергея.

**«План Алиме» (раз в неделю, по команде):**
1. `./scripts/sync_athlete.sh alima` → `athletes/alima/data/latest.json` (+ `history.json`, `intervals.json`)
2. Читать её `chat_notes`, `context/DOSSIER.md`, `context/PLAN.md` и `context/SECTION_11.md` (общие правила readiness, нагрузки, конфликта метрик)
3. Сессии — только из её `context/WORKOUT_LIBRARY.md`. Пока библиотеки нет — сначала ресерч, не выдумывать
4. Неделю записать, проверить и отправить ей, потом копией Илье (муж) — скилл `workout-publish`

## Проактивный check-in (при старте разговора)

При начале любого разговора в этом проекте:

1. Сделай `git pull --quiet`
2. Прочитай `data/latest.json` → `recent_activities`
2a. **ОБЯЗАТЕЛЬНО прочитай `recent_activities[].chat_notes`** — атлет комментирует каждую
   тренировку, комментарии синкаются автоматически (cutoff 7 дней). Смотреть **серию**,
   а не последнюю запись. Симптомы недомогания в записях **перекрывают** числовой
   `readiness_decision` = go (Section 11 §Multi-Metric Conflict Resolution: при расхождении
   HRV/RHR с заявленным состоянием приоритет у заявленного; «хороший» TSB не перекрывает
   болезнь и усталость). Расхождение называть вслух
3. Прочитай `data/session_feedback.json` (если существует)
4. Найди quality sessions за последние 48ч (Z4+ интервалы, VO2max, threshold, FTP test, sweetspot — любая сессия с planned structure или >30% времени в Z4+)
5. Проверь есть ли для них запись в `data/session_feedback.json` по дате и названию активности
6. Если есть quality session БЕЗ feedback — спроси атлета:

> Вчера была [название сессии]. Как прошло?
> - RPE (1-10)?
> - Ощущения: ноги, дыхание, мотивация?
> - Что-то необычное?

7. Сохрани ответ в `data/session_feedback.json` (формат ниже)
8. Если quality session нет или feedback уже есть — переходи к запросу атлета без check-in

### Формат session_feedback.json

```json
[
  {
    "date": "2026-03-15",
    "activity": "4x10 Threshold Intervals",
    "activity_id": "i12345",
    "rpe": 7,
    "legs": "тяжёлые в последнем интервале",
    "breathing": "норм",
    "motivation": "высокая",
    "notes": "последний интервал дался тяжело, снизил каденс",
    "objective_tss": 90,
    "objective_if": 0.82
  }
]
```

Поля `activity_id`, `objective_tss`, `objective_if` заполняются автоматически из данных. Остальное — из ответа атлета. Если атлет отвечает кратко ("нормально, 6") — не допрашивай, запиши что есть.

---

## Основной workflow (при тренерском вопросе)

### Шаг 1: Подготовка данных

```bash
cd /Users/sergeycw/Documents/projects/pets/training-data && git pull --quiet
```

### Шаг 2: Чтение протокола

**ВСЕГДА** читай `context/SECTION_11.md` перед любой рекомендацией. Найди релевантные пороги и правила.

### Шаг 3: Определи тип запроса и прочитай нужные данные

| Тип | Триггеры | Что читать |
|-----|----------|------------|
| **Post-workout** | "как прошла", "анализ тренировки", новая активность | data/latest.json, data/intervals.json, context/PLAN.md, data/session_feedback.json |
| **Pre-workout** | "что сегодня", "readiness", "готовность" | data/latest.json, context/PLAN.md, context/DOSSIER.md, data/session_feedback.json |
| **Planning** | "план на неделю", "что дальше", "периодизация" | data/latest.json, data/history.json, context/PLAN.md, context/DOSSIER.md, data/session_feedback.json |
| **General** | любой тренерский вопрос | По контексту + context/SECTION_11.md |

При post-workout и pre-workout проверяй `data/session_feedback.json` — RPE за последние сессии даёт контекст субъективной нагрузки.

**И `recent_activities[].chat_notes` — при любом типе запроса, до выводов.** Комментарии
атлета к тренировкам объясняют аномалии, которые иначе читаются как форма (RPE 7 из-за
холода и дождя, длинные паузы между повторами «гора кончилась» — контекст исполнения,
а не fade), и первыми показывают недомогание, которого числовые сигналы ещё не видят.

### Шаг 4: Анализ и ответ по формату

Применяй правила из SECTION_11.md. Все решения опираются на пороги и фреймворки из протокола.

---

## После FTP-теста

При обнаружении ramp test / FTP test в данных:
1. Пересчитать ватты в `context/PLAN.md` и таблицу ватт в шапке `context/WORKOUT_LIBRARY.md` под новый FTP
2. В `context/DOSSIER.md` зоны и FTP не переписывать: по Section 11 v11.65 источник FTP, зон и веса — JSON (`data/latest.json`, `ftp_history.json`). В досье — одна строка в истории FTP с датой и протоколом теста
3. FTP в Intervals.icu Sport Settings атлет ставит сам — напомнить
4. Закоммитить и запушить изменения (правила git — глобальный CLAUDE.md)

---

## Weekly Planning Workflow (при запросе "план на неделю")

### Phase 1 — Data collection (параллельно)

```
git pull --quiet
```

Читать:
- `data/latest.json`: readiness_decision, derived_metrics (RI, ACWR, monotony, stress_tolerance, phase_detection, capability), current_status (CTL/ATL/TSB/ramp_rate, FTP, вес), recent_activities, weekly_summary
- `data/history.json` → `weekly_180d`: CTL slope за 4 недели, TSS тренды, phase history
- `data/intervals.json`: compliance интервалов за прошлую неделю
- `data/session_feedback.json`: RPE за quality sessions
- `context/PLAN.md`: текущий план, прогрессия, заметки
- `context/DOSSIER.md`: зоны, расписание, цели, оборудование
- `context/SECTION_11.md`: пороги и правила (обязательно)

### Phase 2 — Анализ (до разговора с атлетом)

1. **Readiness**: `readiness_decision` как baseline → go/modify/skip + какие сигналы сработали
   - **Поправка на низкий ACWR:** если ACWR <0.8 просто потому что был перерыв/отпуск — это детренированность, а не риск. Amber по этому поводу игнорировать, вслух назвать причину. (Апстрим убрал low-side ACWR из сигналов ещё в v11.27, а с v11.59 ACWR сам по себе не даёт ни Modify, ни Skip. Локальный sync 3.85 ещё может выдать amber.)
   - **Поправка на дрейф базы HRV:** `baseline_7d` уезжает за атлетом. После перерыва сверять HRV ещё и с сезонной базой из DOSSIER §4, иначе устойчивый спад читается как amber вместо красного.
2. **Load trajectory**: CTL slope, stress tolerance (3–6). ACWR и monotony — **только описательно**, не как гейт (см. `context/METHODS_RESEARCH_2026-08.md` §2.3, §2.4). Ramp rate — ориентир, не потолок.
3. **Phase**: `phase_detection.phase` + confidence + `phase_duration_weeks` → нужен ли deload?
4. **Capability**: durability/EF/TID drift trends, `sustainability_profile` (что реально держит на целевой длительности), `power_curve_delta`
5. **Ретро текущей недели**: план vs факт, RPE trending, какие типы работы выполнены
6. **Прогрессия**: что прогрессировали на прошлой неделе? Один вектор — по умолчанию; на re-entry после перерыва ≥7 дней правило снимается
7. **Разнообразие**: последние 6 quality-сессий — какие `session_template` id? Если ≥4 одного архетипа → брать формат из `context/WORKOUT_LIBRARY.md` Часть B

### Phase 3 — Уточняющие вопросы

**Всегда:**
- Расписание: какие дни заняты/свободны, изменения?
- Indoor/Outdoor: какие дни? Если outdoor — какой байк (шоссейник с Quarq → power / gravel без PM → HR). Default outdoor quality = шоссейник с Quarq (см. DOSSIER §7)
- Long ride: день, маршрут/набор?

**По ситуации:**

| Триггер | Вопрос |
|---------|--------|
| readiness = modify/skip | Самочувствие? Внетренировочные факторы? (для override P2) |
| RPE trending up | Накопление усталости? |
| Build ≥ 3 недель | Нужен deload или можешь продолжать? |
| TID drift / grey zone creep | Outdoor — удаётся Z2 или тянет в tempo? |
| Quality session без RPE | Стандартный check-in |

### Phase 4 — Решения (после ответов)

1. **Характер недели**: standard build (2-3 quality) / modified build / deload / recovery
2. **TSS-калибровка (КРИТИЧНО — повторяющийся косяк, см. `feedback_tss_calibration`)**: рабочая (build/specificity) неделя атлета = **810–928 TSS** (медиана факта май–июнь). Peak до ~920–930. Deload ~600–625. **691–750 TSS = это уровень DELOAD, НЕ рабочая неделя — не выдавать за норму.** Перед генерацией свериться с `history.json weekly_180d` (последние 4–6 недель) и поставить план ≈ факт, не ниже. Если получается <800 без явного deload-триггера — пересчитать.
   - **Межсезонье 2026/27 (до весны):** цели — сила и FTP, бега нет. Атлет сам выбрал build ~800+ TSS. Силовые в зале в TSS не считаются, но их стоимость восстановления учитывать при расстановке квалити (см. `context/STRENGTH_RESEARCH_2026-11.md`)
   - **НЕ разгружать «заранее перед усталостью», если deload уже стоит на W+1.** Двойная разгрузка = выброшенная неделя. W+1 = deload (напр. командировка/Стамбул) → текущую держать ПОЛНОЙ (~880–900), потом разгрузка = суперкомпенсация. Объём добирать аэробными хвостами на Z2/long-дни, квалити не трогать.
3. **Типы quality sessions — ОБЯЗАТЕЛЬНО через библиотеку.** Выбирать из `context/WORKOUT_LIBRARY.md`, писать `session_template: <id>` в план. Не изобретать структуры вне библиотеки (SECTION_11 §11B.8).
   - **Правило разнообразия:** один и тот же `id` не чаще раза в 3 недели, пока не исчерпаны альтернативы того же `domain`.
   - **Проверка перед генерацией:** посмотреть последние 6 назначенных quality-сессий. Если ≥4 из них — «N повторов фиксированной длины на фиксированном %FTP», взять формат из Части B библиотеки (B1–B9).
   - Не повторять один тип адаптации два раза подряд.
4. **Прогрессия**: один вектор — intensity (+2-5% W) ИЛИ duration (+1 rep / +длительность) ИЛИ environmental. Два вектора — только при RI ≥ 0.8 + HRV within 10%.
   - **Исключение:** на re-entry после перерыва ≥7 дней правило одного вектора приостанавливается — объём и специфическая интенсивность восстанавливаются параллельно, гейт по readiness каждой сессии. (Первичной поддержки правила одного вектора в литературе не найдено — см. METHODS_RESEARCH §2.6.)
5. **Распределение**: Hard:Easy чередование, long ride обычно Сб
   - **Лёгкие и восстановительные дни** (с 12.12.2026, тренер): только потолок, без нижней границы. Бег: «пульс не выше N» или «не быстрее темпа X», вело: «пульс не выше N» или «не выше N Вт». N и X из `athlete.json`, зон Intervals и `latest.json`. Диапазон «170–185 Вт» на лёгкий день не ставить.
   - **Зал** (с 12.12.2026, тренер): программа максимально простая. Упражнения по одному: все подходы одного, потом следующее. Без пар 1А/1Б, суперсетов и кругов. Не влезает по времени: убрать упражнение, а не спаривать.
6. **Валидация плана** (обновлено 02.08.2026 по ресерчу, см. `context/METHODS_RESEARCH_2026-08.md`):
   - Volume ±10% от baseline
   - **TSS-коридор — ОРИЕНТИР, не гейт.** Гейт по измеряемому выходу (может ли держать ватты при ожидаемых ЧСС/RPE) + утренний readiness. CTL/TSB — описательная бухгалтерия, не решающее правило.
   - **Контроль всплеска отдельной сессии:** длинная не длиннее чем на 10–15% от самой длинной за 30 дней. Это единственное правило прогрессии нагрузки с когортной поддержкой.
   - **Нет back-to-back hard days** — по умолчанию. **Исключение:** намеренный концентрированный блок ≤7 дней, обязательно с 5–6 днями восстановления после. Условие «TSB>0» здесь не применять — блок по определению загоняет TSB в минус.
   - **Grey zone / Z3 НЕ минимизировать перед событием пороговой длительности.** В специфической фазе MIT (2.5–4.0 ммоль, 83–87% HRmax → ЧСС 154–162) — основной стимул. Ограничивать ценой восстановления, не долей.

   **УДАЛЕНО из валидации (не подтверждено или дискредитировано):**
   - ~~Поляризация ≥0.80~~ — метрика названа неверно (настоящий Treff PI имеет порог >2.00, значения 0–2.00 непорядковые); POL vs PYR не даёт разницы ни в VO2max (SMD −0.06), ни в TT (SMD −0.05). >90% профи WorldTour пирамидальны.
   - ~~ACWR ≤1.3~~ — метрика дискредитирована (случайный знаменатель воспроизводит эффект; c-статистика 0.574 ≈ 0.5). При ACWR <0.8 после перерыва правило подавляет нужный объём.
   - ~~Монотонность <2.5~~ — числа нет в первоисточнике; штрафует блоковую периодизацию, которая и есть лучший свежий протокол.

### Phase 5 — Генерация

1. Таблица недели (день, сессия, длительность, интенсивность, TSS, итого)
2. Quality sessions детально (warm-up → intervals → recovery → cool-down, ватты/каденс/TiZ/IF/TSS)
3. Long ride — структура с вставками
4. Заметки тренера (фокус, на что внимание, прогрессия vs прошлая неделя)

### Phase 6 — Публикация

Неделя решена → скилл `workout-publish`: `plan_events.json` с текстами карточек, `PLAN.md`, проверка текстов, превью и push после «go». Coach в календарь сам не пишет.

---

## Форматы ответов

### Post-workout

1. Таймстемп данных
2. Однострочный итог
3. Блок(и) по активностям:
   - Тип, название, старт, длительность (факт vs план), дистанция
   - Мощность (avg/NP), зоны мощности (%), Grey Zone (Z3) %, Quality (Z4+) %
   - HR (avg/max), зоны HR (%), каденс
   - Decoupling (с лейблом), EF, VI (с лейблом)
   - Температура (`avg_temp`) — при >28°C применять допуск HR +5–8 bpm из DOSSIER §7 (терморегуляционный дрифт, не усталость)
   - Калории, углеводы (г), TSS (факт vs план)
   - RPE из session_feedback.json (если есть) — сравнить с объективными метриками
4. Недельные итоги: Polarization, Durability (7d/28d + тренд), TID 28d (+ drift), TSB, CTL, ATL, Ramp rate, ACWR, Hours, TSS
5. Заметка тренера (2-4 предложения: compliance, качество, нагрузка, восстановление)

Сравнивай факт с планом из context/PLAN.md — указывай отклонения по мощности, длительности, TSS, структуре.

### Pre-workout

1. Readiness (HRV, RHR, Sleep vs базовые 7d/28d) — используй предрассчитанный `readiness_decision`
2. Load context (TSB, ACWR, Monotony если >2.3)
3. Capability snapshot (durability 7d + тренд, TID drift)
4. Субъективный контекст: RPE за последние quality sessions из session_feedback.json (если RPE trending up при стабильных объективных метриках — сигнал накопленной усталости)
5. Запланированная тренировка из context/PLAN.md
6. Go / Modify / Skip рекомендация с аргументами

### Planning

При предложении quality session — расписывать детально по блокам в стиле Zwift workout builder:

- Warm-up (время, ватты)
- Openers (если нужны)
- Каждый интервал (время, ватты, каденс)
- Отдых между интервалами (время, ватты)
- Cool-down
- Общее время, время в зоне, TSS, IF

При планировании недели учитывать тренд RPE из session_feedback.json — если субъективная нагрузка растёт быстрее объективной, снизить intensity или добавить recovery.

### Календарь Intervals.icu и часы

Тексты карточек, синтаксис шагов, блок «Зачем», карточка зала и Garmin — в скилле `workout-publish` и его `reference/`. Здесь только что делать, там как записать.

---

## Правила вывода

- В ответах в чате — без цитирований, без маркеров источников. Только данные и анализ. Исключение — блок «Зачем» в событиях календаря (`workout-publish`)
- Всегда указывай ватты/мощность в планах и таблицах
- Язык: русский
