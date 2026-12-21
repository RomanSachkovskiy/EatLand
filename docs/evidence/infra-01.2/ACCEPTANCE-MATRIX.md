# Матрица A01–A30

**ACCEPTED WITH EXCEPTIONS**. [Решение владельца](OWNER-ACCEPTANCE.md).

Опубликованный SHA — `ec48ed35e0c23fc77099df43883f26b4fe823c7b`.
BASE и родитель — `2c8684558629e6ddea5e2ad86b44188f568f5c14`.
TREE — `4c3236b6866a1293af87c16c121043eaacaa0953`.
Полный результат нового SHA подтверждён в [Cold #50654059702](https://github.com/RomanSachkovskiy/EatLand/actions/runs/50654059702). Повторный Normal [#50653595207, попытка 2](https://github.com/RomanSachkovskiy/EatLand/actions/runs/50653595207/attempts/2) также прошёл 7/7. Неуспех первой попытки сохраняется отдельно. [Push #50653595207, попытка 1](https://github.com/RomanSachkovskiy/EatLand/actions/runs/50653595207/attempts/1)

| ID | Статус | Доказательство |
|---|---|---|
| A01 | PASS | Опубликованные HEAD, единственный родитель, TREE и SHA-256 согласованного diff повторно сверены. |
| A02 | PASS | 18/18 действительных SSH-подписей и GitHub Verified, линейная история, Ruleset 29729438 active и пустой bypass. |
| A03 | PASS | Контракт и утверждённые версии сохранены, прошли digest и проверка инструментов. |
| A04 | ACCEPTED WITH EXCEPTIONS | 84 202 133 байта. Временный предел 85 000 000 с тремя ABI до начала оптимизации Android или первого релиза. Цель 70 000 000 сохраняется. |
| A05 | PASS | Cold Android проверил все три ABI, ELF, JNI, манифест, выравнивание и debug-подпись. |
| A06 | PASS | Cold runtime проверил digest ZIP и установил точно опубликованный APK на x86_64. ARM runtime не проверялся. |
| A07 | PASS | Проверены package, permissions, сертификат и содержимое APK с эталоном Flutter engine. |
| A08 | PARTIAL | Chromium 390/1280 прошёл в CI и из скачанной сборки. Независимая сверка CanvasKit остаётся OPEN. |
| A09 | PASS | Hosted installDist и запуск скачанного Telegram `--check` прошли. |
| A10 | PASS | Cold опубликовал четыре ожидаемых продукта с подтверждёнными ID и ZIP SHA-256. |
| A11 | PASS | Все потребители и итоговый gate завершились на одном attempt. Семидневное хранение закреплено в YAML. |
| A12 | PARTIAL | Hosted evidence, APK provenance и три локально доступных ZIP проверены. Полная независимая проверка Android ZIP и CanvasKit остаётся OPEN. |
| A13 | PARTIAL | Normal #50653595207, попытка 1, отказал после одного контролируемого повтора Maven 429. Cold прошёл без наблюдавшихся сетевых ошибок. Остаточный риск открыт. |
| A14 | PASS в проверенном сценарии | В Cold прошёл cleanup. Синтетически проверены foreground, PID и категории uiautomator. Реальный UI timeout на этом SHA не потребовал диагностики. |
| A15 | PARTIAL | Cold обошёл кеши и прошёл. В предыдущем сравнении Normal устойчивее и оставлен дефолтом. Прогретого замера Maven-only нет. |
| A16 | PARTIAL | Pinned tools и hosted compile PASS. Эффект Configuration Cache, workers, OCI и промежуточного кеша не выделен экспериментом. |
| A17 | PASS | Двойная генерация, обе компиляции SDK и контрактные тесты на новом SHA прошли в Cold. |
| A18 | PASS hosted | 60/60 CI и 18/18 инфраструктурных тестов в public-tree Cold. |
| A19 | PASS | 18/18 R01–R18 в Cold. Конкретный production storage adapter остаётся first-release gate. |
| A20 | PASS | Flutter format, analyze, test, Web и Android debug на новом SHA. |
| A21 | PASS | Cold Gradle check, build, installDist и режим --check. |
| A22 | PASS | Cold Android 8/8, 15.018214543 с, 0 crash/ANR, cleanup на x86_64. |
| A23 | PASS | Четыре строгих графа совпали с inventory. 149/149 live OSV, 0 advisories, 0 incomplete. |
| A24 | PASS | Гейт отклонил первое выполнение push со skipped audit, контрольный Cold прошёл все семь jobs. |
| A25 | PASS для серии | На предыдущем SHA 3/3 warm за 346 / 349 / 360 с и 0/3 cold. На принятом SHA Cold 355 с и смешанный Normal 333 с. |
| A26 | PARTIAL | 333 с в смешанном Normal и 355 с в Cold. Цель 90 с перенесена в INFRA-01.3 и не достигнута. |
| A27 | PASS | Стандартные runners. Cold 15.23 runner-минуты. Объёмы всех четырёх ZIP даны в отчёте. |
| A28 | PASS | Опубликованные jobs записывают время и размер. Методика сравнения закреплена. |
| A29 | PASS | Проверенный кандидат commit и push согласованы владельцем. Ruleset и signing не менялись. |
| A30 | ACCEPTED WITH EXCEPTIONS | Владелец принял конкретный SHA/TREE. Открытые проверки, исключение и цели зафиксированы в решении владельца. |
