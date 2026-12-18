# INFRA-01 — сопоставление 52 разделов с исправлениями INFRA-01.2

Статусы исторической матрицы сохранены. Нумерация A01–A30 в отчёте
повторной проверки сверена с §14 исходного задания. Здесь указан способ проверки
применительно к кандидату. PENDING означает необходимую повторную
проверку после публикации или решение владельца.

| § | Требование | Как проверено для INFRA-01.2 |
|---|---|---|
| 1 | Goal | PARTIAL — базовый контур сохранён, финальные сборки и цели PENDING |
| 2 | Project state | PASS — HEAD, origin/main и опубликованный BASE сверены |
| 3 | Existing Cloud | PASS — использовано существующее окружение EatLand |
| 4 | Prerequisites | PASS — контрольные суммы и восстановление TREE |
| 5 | Architecture | PASS — границы приложений и сервера проверены по staged diff |
| 6 | Closed logic | PASS — check_public для полного индекса |
| 7 | Signing configuration | PASS — существующий настройщик и конфигурация сохранены |
| 8 | Bundle format | PASS — 18 синтетических тестов с Unix-сокетами |
| 9 | Secret use | PASS — чувствительные bindings исключены из обычных команд, CI guard сохранён |
| 10 | Signing helper | PASS — подписант не изменён, регрессия проверена синтетически |
| 11 | Trust model | PASS — check_history проверил 12 owner commits BASE |
| 12 | Git rules | PASS — отдельные разрешения commit и push сохранены |
| 13 | Root commit | PASS — исторический signed root входит в 12 проверенных коммитов |
| 14 | Successor | PASS — линейная история опубликованного BASE проверена |
| 15 | Signer tests | PASS — 18/18 после повторного запуска с Unix-сокетами |
| 16 | Public contract | PASS — контракт 1.0.0 и разрешённые GET совпадают |
| 17 | Transfer | PASS — ранее утверждённые пять файлов сохранены |
| 18 | Import | PASS — staged diff contracts пуст |
| 19 | Contract validation | PARTIAL — локальная проверка PASS, проверка закреплённым Generator PENDING |
| 20 | Structure | PASS — структура Android/Web/Telegram/SDK сохранена |
| 21 | Tool versions | PENDING — подтверждение версий инструментов на фактических runners |
| 22 | Cloud setup | PENDING — hosted setup и эмулятор; отдельный Cloud Build не нужен |
| 23 | Dart SDK | PENDING — анализ и компиляция Dart SDK на hosted |
| 24 | Kotlin SDK | PENDING — компиляция Kotlin SDK и строгие зависимости на hosted |
| 25 | Generated storage | PENDING — двойная независимая генерация на hosted |
| 26 | Contract tests | PENDING — Flutter и Kotlin contract fixtures на hosted |
| 27 | Flutter shell | PENDING — полный Flutter build/analyze/test на hosted |
| 28 | UX directions | PASS — продуктовые UX-направления ROADMAP сохранены |
| 29 | Android | PENDING — реальный APK, JNI и устройство; синтетические ELF load segments и teardown PASS |
| 30 | Web | PENDING — реальный Web, Chromium на двух размерах и скачанный ZIP; offline payload PASS synthetic |
| 31 | Telegram | PENDING — реальный Telegram, installDist и запуск --check; offline payload PASS synthetic |
| 32 | Client security | PARTIAL — исходники приложений сохранены; клиентские runtime/contract tests PENDING |
| 33 | Dependencies | PENDING — строгие графы и живой OSV; gate отрицательные тесты PASS |
| 34 | Public repository guard | PASS — сканирование staged и синтетические отрицательные проверки |
| 35 | Licence | PENDING — лицензия исходников у владельца, binary notices до выпуска |
| 36 | GitHub Actions | PARTIAL — YAML, синтаксис и pinned Actions PASS; hosted checks PENDING |
| 37 | CI signature | PARTIAL — BASE 12/12 криптографически PASS; будущий TIP PENDING |
| 38 | Main protection | PASS — правила не изменялись, используются данные последней опубликованной проверки |
| 39 | Retention | PASS — R01–R18 локально; физический адаптер требует отдельной приёмки |
| 40 | Documentation | PASS — HANDOFF, DEVELOPMENT, ROADMAP и отчёт обновлены |
| 41 | README | PASS — README и ссылки на рабочие инструкции сохранены |
| 42 | Positive checks | PARTIAL — локальные проверки PASS, hosted suite PENDING |
| 43 | Negative checks | PASS — локальные отрицательные проверки CI и инфраструктуры |
| 44 | Evidence | PARTIAL — локальный архив доказательств, hosted checksums PENDING |
| 45 | Scope | PASS — staged scope относится к INFRA-01.2 |
| 46 | Economy | PASS — исходный кандидат восстановлен без повторной реализации |
| 47 | First commit preparation | PASS — подготовлен согласуемый staging, будущий коммит требует разрешения |
| 48 | Post-commit | PENDING — проверки после отдельно разрешённого коммита |
| 49 | Post-push | PENDING — проверка нового SHA после отдельно разрешённого push |
| 50 | Independence | PENDING — независимый аудит и формальная приёмка |
| 51 | Report | PASS — подготовлен отдельный отчёт, матрица и журналы |
| 52 | Final requirements | PENDING — итоговое решение владельца |
