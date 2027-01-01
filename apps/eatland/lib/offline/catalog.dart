import 'schedule.dart';

import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'profile.dart';
import 'kitchen.dart';
import 'measures.dart';
import 'forms.dart';

const sections = {
  'recipe': 'Рецепты',
  'lot': 'Холодильник',
  'product': 'Продукты',
};
const statuses = [
  'Актуален',
  'Скоро истекает',
  'Сегодня',
  'Истёк',
  'Запас закончился',
  'Срок неизвестен',
];

class Catalog extends StatefulWidget {
  const Catalog(
    this.db,
    this.profile,
    this.section, {
    this.revision,
    this.restore,
    this.openSection,
    super.key,
  });
  final int? revision;
  final VoidCallback? restore;
  final ValueChanged<String>? openSection;
  final KitchenRepository db;
  final Profile? profile;
  final String section;
  @override
  State<Catalog> createState() => _CatalogState();
}

class _CatalogState extends State<Catalog> {
  KitchenRepository get db => widget.db;
  late String table = widget.section;
  String query = '',
      filter = 'Все',
      sort = 'По названию',
      category = '',
      equipment = '';
  bool starred = false, preferences = false, loading = true, failed = false;
  int? minutes, portions;
  int reset = 0;
  String problem = '';
  bool stale = false;
  Timer? clock;
  String today = dateKey(DateTime.now());
  @override
  void initState() {
    super.initState();
    load();
    clock = Timer.periodic(const Duration(seconds: 30), (_) {
      final day = dateKey(DateTime.now());
      if (day != today) setState(() => today = day);
    });
  }

  @override
  void dispose() {
    clock?.cancel();
    super.dispose();
  }

  Future<void> load() async {
    setState(() {
      loading = true;
      failed = false;
      stale = false;
      problem = '';
    });
    try {
      await db.load(profileRevision: widget.revision);
    } catch (e) {
      stale = e is StaleProfile;
      if (e is FormatException) problem = e.message;
      failed = true;
    }
    if (mounted) setState(() => loading = false);
  }

  Future<void> open(String kind, RowData row) async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => Details(db, widget.profile, kind, row, portions),
      ),
    );
    if (mounted) setState(() {});
  }

  void switchTo(String kind) => setState(() {
    reset++;
    table = kind;
    query = category = equipment = '';
    sort = 'По названию';
    filter = 'Все';
    preferences = starred = false;
    minutes = portions = null;
  });
  Widget search(
    String label,
    ValueChanged<String> change, {
    bool number = false,
  }) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: TextField(
      keyboardType: number ? TextInputType.number : TextInputType.text,
      decoration: InputDecoration(
        labelText: label,
        border: const OutlineInputBorder(),
        prefixIcon: const Icon(Icons.search),
      ),
      onChanged: (s) => setState(() => change(norm(s))),
    ),
  );
  int? positive(String s, int max) {
    final n = int.tryParse(s);
    return n == null || n < 1 || n > max ? null : n;
  }

  bool matches(RowData row, Estimate e) {
    final p = widget.profile?.preferences;
    final tools = (row['equipment'] as String? ?? '')
        .split(',')
        .map(norm)
        .where((s) => s.isNotEmpty);
    final kitchens = p?[Preference.cuisines]?.map(norm);
    final owned = p?[Preference.appliances]?.map(norm);
    if (preferences &&
        (e.blocked ||
            e.optionalRisk ||
            kitchens != null &&
                kitchens.isNotEmpty &&
                !kitchens.contains(norm(row['cuisine'] ?? '')) ||
            owned != null && !tools.every(owned.contains)))
      return false;
    final limit =
        minutes ??
        (preferences ? widget.profile?.limits[Limit.dishMinutes] : null);
    if (limit != null &&
        (row['prep'] == null ||
            row['cook'] == null ||
            row['prep'] + row['cook'] > limit))
      return false;
    if (!norm(row['cuisine'] ?? '').contains(category) ||
        !norm(row['equipment'] ?? '').contains(equipment))
      return false;
    return switch (filter) {
      'Всё есть' => e.status == 'Всё есть',
      'Не хватает одного' =>
        !e.blocked && !e.optionalRisk && !e.incomplete && e.shortCount == 1,
      'До двух' =>
        !e.blocked && !e.optionalRisk && !e.incomplete && e.shortCount <= 2,
      'Неопределённость' => e.incomplete || e.optionalRisk,
      _ => true,
    };
  }

  @override
  Widget build(BuildContext context) {
    if (loading) return const Center(child: CircularProgressIndicator());
    if (failed || db.unavailable)
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Semantics(
            liveRegion: true,
            child: Text(
              problem.isEmpty ? 'Не удалось сверить данные.' : problem,
            ),
          ),
          FilledButton(
            onPressed: stale ? widget.restore ?? load : load,
            child: Text(
              db.notice.isEmpty
                  ? 'Данные недоступны. Повторить'
                  : '${db.notice} Повторить чтение',
            ),
          ),
        ],
      );
    final recipes = table == 'recipe', stock = table == 'lot';
    final products = db.products;
    final groups = <String, List<RowData>>{};
    for (final l in db.rows('lot')) {
      groups.putIfAbsent(l['product'], () => []).add(l);
    }
    String name(RowData row) =>
        stock ? (products[row['product']]?['name'] ?? 'Продукт') : row['name'];
    Estimate estimate(RowData row) {
      final ids = (row['items'] as List).map((i) => i['product']).toSet();
      return calculate(
        row,
        ids.expand<RowData>((id) => groups[id] ?? []),
        portions ?? row['portions'],
        today,
        widget.profile,
        current: products,
      );
    }

    final info = <String, String>{};
    final rows = <RowData>[];
    for (final row in db.rows(table)) {
      if (row['deleted'] == true ||
          (row['archived'] == true) != (filter == 'Архив'))
        continue;
      if (!norm(
        [
          name(row),
          row['tags'],
          row['category'],
          row['shop'],
          row['note'],
          row['description'],
        ].whereType<String>().join(' '),
      ).contains(query))
        continue;
      String summary;
      if (recipes) {
        if (starred && row['favorite'] != true) continue;
        if ((filter == 'Все' || filter == 'Архив') &&
            !preferences &&
            minutes == null &&
            category.isEmpty &&
            equipment.isEmpty) {
          rows.add(row);
          continue;
        }
        final e = estimate(row);
        if (!matches(row, e)) continue;
        summary = '${e.status} · порций: ${portions ?? row["portions"]}';
      } else if (stock) {
        final state = freshness(row, today, db.threshold);
        if (filter != 'Все' && filter != row['location'] && filter != state)
          continue;
        summary =
            '${quantity(row["remaining"]).show()} ${row["unit"]} · ${row["location"]}\n$state ${row["expiry"] ?? ""}';
      } else {
        if (!norm(row['category'] ?? '').contains(category)) continue;
        summary =
            '${row["category"] ?? "Мой продукт"} · ${row["base"]} · партий: ${groups[row["id"]]?.length ?? 0}';
      }
      info[row['id']] = summary;
      rows.add(row);
    }
    String order(RowData r) => switch (sort) {
      'Ближайшие сроки' => (r['expiry'] ?? '') == '' ? '9999' : r['expiry'],
      'Недавние' => '${9999999999999 - (r["updated"] ?? 0)}',
      _ => stock ? norm(name(r)) : r['normalized'],
    };
    rows.sort((a, b) => order(a).compareTo(order(b)));
    final filtered =
        query.isNotEmpty ||
        filter != 'Все' ||
        category.isNotEmpty ||
        equipment.isNotEmpty ||
        starred ||
        preferences ||
        minutes != null ||
        portions != null;
    String emptyMessage() {
      if (filtered) return 'Ничего не найдено. Измените условия поиска.';
      if (db.rows(table).any((r) => r['deleted'] != true)) {
        return 'Активных записей нет. Проверьте архив в фильтрах.';
      }
      if (stock) {
        return 'Холодильник пуст. Добавьте партию и выберите '
            'или создайте продукт в форме.';
      }
      if (recipes) {
        return 'Личных рецептов пока нет. Создайте рецепт '
            'с ингредиентами для плана питания.';
      }
      return 'Продуктов пока нет. Создайте первый продукт.';
    }

    final color = stock ? const Color(0xff006963) : const Color(0xff225634);
    return Column(
      children: [
        Expanded(
          child: ListView.builder(
            key: ValueKey((table, reset)),
            padding: const EdgeInsets.all(16),
            itemCount: rows.length + 1,
            itemBuilder: (context, index) {
              if (index == 0)
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    if (db.notice.isNotEmpty) Text(db.notice),
                    Text(
                      sections[table]!,
                      style: Theme.of(context).textTheme.headlineMedium
                          ?.copyWith(color: color, fontWeight: FontWeight.bold),
                    ),
                    Wrap(
                      spacing: 8,
                      children: [
                        IconButton(
                          tooltip: 'Обновить',
                          icon: const Icon(Icons.refresh),
                          onPressed: load,
                        ),
                        for (final k in sections.keys)
                          if (k != table)
                            TextButton(
                              onPressed: () =>
                                  (widget.openSection ?? switchTo)(k),
                              child: Text(sections[k]!),
                            ),
                      ],
                    ),
                    if (stock) ...[
                      Text(
                        'Позиций: ${db.positions.length} из ${db.capacity} · неизвестный срок не гарантирует безопасность',
                      ),
                      TextButton(
                        onPressed: () async {
                          await editRow(
                            context,
                            db,
                            'setting',
                            db.rows('setting').firstOrNull,
                          );
                          if (mounted) setState(() {});
                        },
                        child: Text('Предупреждать за ${db.threshold} дн.'),
                      ),
                    ],
                    if (rows.isEmpty)
                      Semantics(liveRegion: true, child: Text(emptyMessage())),
                    if (rows.isEmpty && filtered)
                      TextButton(
                        onPressed: () => switchTo(table),
                        child: const Text('Сбросить поиск и фильтры'),
                      ),
                    search('Поиск', (s) => query = s),
                    if (recipes)
                      Wrap(
                        spacing: 6,
                        children: [
                          for (final s in [
                            'Всё есть',
                            'Не хватает одного',
                            'До двух',
                          ])
                            FilterChip(
                              label: Text(s),
                              selected: filter == s,
                              onSelected: (v) =>
                                  setState(() => filter = v ? s : 'Все'),
                            ),
                          FilterChip(
                            label: const Text('Избранное'),
                            selected: starred,
                            onSelected: (v) => setState(() => starred = v),
                          ),
                        ],
                      ),
                    ExpansionTile(
                      title: const Text('Фильтры и сортировка'),
                      children: [
                        choice('Показать', filter, [
                          'Все',
                          if (stock) ...[
                            ...statuses,
                            ...locations,
                          ] else
                            'Архив',
                          if (recipes) ...[
                            'Всё есть',
                            'Не хватает одного',
                            'До двух',
                            'Неопределённость',
                          ],
                        ], (v) => setState(() => filter = v)),
                        choice('Порядок', sort, [
                          'По названию',
                          'Недавние',
                          if (stock) 'Ближайшие сроки',
                        ], (v) => setState(() => sort = v)),
                        if (!stock)
                          search(
                            recipes ? 'Кухня' : 'Категория',
                            (s) => category = s,
                          ),
                        if (recipes) ...[
                          search('Оборудование', (s) => equipment = s),
                          search(
                            'До минут',
                            (s) => minutes = positive(s, 2880),
                            number: true,
                          ),
                          search(
                            'Порций для подбора',
                            (s) => portions = positive(s, 1000),
                            number: true,
                          ),
                          SwitchListTile(
                            title: const Text('Учитывать предпочтения'),
                            value: preferences,
                            onChanged: (v) => setState(() => preferences = v),
                          ),
                        ],
                      ],
                    ),
                  ],
                );
              final row = rows[index - 1];
              return Card(
                color: stock
                    ? const Color(0xffe2f5f2)
                    : const Color(0xfff1f5df),
                child: ListTile(
                  leading: Icon(
                    stock
                        ? Icons.kitchen_outlined
                        : recipes
                        ? Icons.menu_book_outlined
                        : Icons.eco_outlined,
                    color: color,
                  ),
                  title: Text(name(row)),
                  subtitle: Text(
                    info[row['id']] ??
                        '${estimate(row).status} · порций: ${portions ?? row["portions"]}',
                  ),
                  trailing: Icon(
                    row['favorite'] == true
                        ? Icons.favorite
                        : Icons.chevron_right,
                    color: color,
                  ),
                  onTap: () => open(table, row),
                ),
              );
            },
          ),
        ),
        Padding(
          padding: const EdgeInsets.all(12),
          child: SizedBox(
            width: double.infinity,
            child: FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: color),
              onPressed: () async {
                final row = await editRow(context, db, table);
                if (!mounted) return;
                setState(() {});
                if (row != null && !db.unavailable) {
                  await open(table, row);
                }
              },
              icon: const Icon(Icons.add),
              label: Text(
                stock
                    ? 'Добавить партию'
                    : recipes
                    ? 'Создать рецепт'
                    : 'Создать продукт',
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class Details extends StatefulWidget {
  const Details(
    this.db,
    this.profile,
    this.table,
    this.initial,
    this.selected, {
    super.key,
  });
  final KitchenRepository db;
  final Profile? profile;
  final String table;
  final RowData initial;
  final int? selected;
  @override
  State<Details> createState() => _DetailsState();
}

class _DetailsState extends State<Details> {
  late RowData row = widget.initial;
  late int count = widget.selected ?? row['portions'] ?? 1;
  KitchenRepository get db => widget.db;
  String get table => widget.table;
  bool busy = false;
  Timer? dayTimer;
  String day = dateKey(DateTime.now());
  @override
  void initState() {
    super.initState();
    dayTimer = Timer.periodic(const Duration(seconds: 30), (_) {
      final now = dateKey(DateTime.now());
      if (day != now) setState(() => day = now);
    });
  }

  @override
  void dispose() {
    dayTimer?.cancel();
    super.dispose();
  }

  final events = <RowData>[];
  bool more = true;
  Future<void> run(Future<void> Function() task) async {
    if (busy) return;
    setState(() => busy = true);
    try {
      await task();
    } catch (e) {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              e is FormatException
                  ? e.message
                  : 'Данные недоступны. Повторите попытку.',
            ),
          ),
        );
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget action(String label, Future<void> Function() task) => OutlinedButton(
    onPressed: busy ? null : () => run(task),
    child: Text(label),
  );
  Widget header(String title) => Padding(
    padding: const EdgeInsets.only(top: 18, bottom: 6),
    child: Text(title, style: Theme.of(context).textTheme.titleLarge),
  );
  Widget line(String text) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 5),
    child: Text(text),
  );
  List<Widget> recipe() {
    final e = calculate(
      row,
      db.rows('lot'),
      count,
      dateKey(DateTime.now()),
      widget.profile,
      current: db.products,
    );
    final factor = Q(row['portions'], count);
    return [
      if (row['archived'] != true)
        action('Добавить в план', () async {
          final clock = await db.clock();
          if (!mounted) return;
          final plan = await draft(context, day, recipe: row, count: count);
          if (plan == null) return;
          await db.save('meal', plan, epoch: clock['epoch'], today: day);
          await db.load(profileRevision: clock['profile']);
          if (mounted)
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text('Блюдо добавлено в план')),
            );
        }),
      Wrap(
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          IconButton(
            tooltip: 'Меньше порций',
            onPressed: count > 1 ? () => setState(() => count--) : null,
            icon: const Icon(Icons.remove_circle_outline),
          ),
          Text('Порций: $count'),
          IconButton(
            tooltip: 'Больше порций',
            onPressed: count < 1000 ? () => setState(() => count++) : null,
            icon: const Icon(Icons.add_circle_outline),
          ),
          action(
            row['favorite'] == true ? 'Из избранного' : 'В избранное',
            () async {
              row = await db.save(table, {
                ...row,
                'favorite': row['favorite'] != true,
              });
            },
          ),
        ],
      ),
      header(e.status),
      for (final n in e.needs) line(n.summary),
      for (final w in e.warnings) line(w),
      line(
        'Проверьте состав и сроки перед приготовлением. Просмотр не меняет запасы.',
      ),
      header('Ингредиенты'),
      for (final i in row['items'])
        line(
          '${(i["label"] ?? "") == "" ? i["facts"]["name"] : i["label"]} · ${(quantity(i["amount"]) * Q(count, row["portions"])).show()} ${i["unit"]} ${i["note"] ?? ""}',
        ),
      if (row['yield'] != null)
        line('Выход исходного блюда: ${quantity(row["yield"]).show()} г'),
      header('Пищевая ценность'),
      line('Расчёт включает ингредиенты по желанию.'),
      for (final pair in [
        ('Выбрано', Q(1)),
        ('Одна порция', Q(1, count)),
        ('Весь рецепт', factor),
        if (row['yield'] != null)
          ('На 100 г', factor * Q(100) / quantity(row['yield'])),
      ]) ...[
        Text(pair.$1, style: Theme.of(context).textTheme.titleMedium),
        line(
          nutrients
              .map(
                (n) => !e.known.contains(n)
                    ? '$n: неизвестно'
                    : '$n: ${(e.totals[n]! * pair.$2).show(2)}${e.missing[n]!.isEmpty ? "" : " (неполно)"}',
              )
              .join(' · '),
        ),
      ],
      for (final n in nutrients)
        if (e.missing[n]!.isNotEmpty)
          line('$n · нет данных: ${e.missing[n]!.join(", ")}'),
      line(e.price(Q(1))),
      header('Приготовление'),
      for (final (i, s) in (row['steps'] as List).indexed) line('${i + 1}. $s'),
      action('Создать копию', () async {
        final copy = cloneRow(row)
          ..addAll(fresh())
          ..remove('version');
        copy.addAll({
          'name': '${row["name"]} (копия)',
          'favorite': false,
          'archived': false,
        });
        for (final i in copy['items']) {
          i['id'] = newLocalId();
        }
        final saved = await editRow(context, db, table, copy);
        if (saved != null) row = saved;
      }),
    ];
  }

  List<Widget> lot() => [
    header('${quantity(row["remaining"]).show()} ${row["unit"]}'),
    line('Изначально: ${quantity(row["initial"]).show()} ${row["unit"]}'),
    line(freshness(row, dateKey(DateTime.now()), db.threshold)),
    line(
      row['minor'] == null
          ? 'Цена неизвестна'
          : '${row["priceKind"]}: ${Budget(row["minor"], row["currency"]).amount} ${row["currency"]}',
    ),
    header('Движение партии'),
    for (final ev in events)
      line(
        '${ev["type"]} · ${quantity(ev["delta"]).show()} ${ev["unit"]} · ${DateTime.fromMillisecondsSinceEpoch(ev["time"]).toLocal()}',
      ),
    if (more)
      action(events.isEmpty ? 'Открыть журнал' : 'Ещё записи', () async {
        final part = await db.page(
          'movement',
          lot: row['id'],
          offset: events.length,
        );
        events.addAll(part);
        more = part.length == 64;
      }),
  ];
  List<Widget> product() => [
    line('На ${quantity(row["basis"]).show()} ${row["base"]}'),
    for (final k in nutrients)
      line('$k: ${row[k] == null ? "неизвестно" : quantity(row[k]).show()}'),
    line('Единицы: ${row["allowed"].join(", ")}'),
    if (row['density'] != null)
      line('Плотность: ${quantity(row["density"]).show()} г/мл'),
    if (row['piece'] != null)
      line('Масса штуки: ${quantity(row["piece"]).show()} г'),
    header('Партии'),
    for (final l in db.rows('lot').where((l) => l['product'] == row['id']))
      ListTile(
        title: Text(
          '${quantity(l["remaining"]).show()} ${l["unit"]} · ${l["location"]}',
        ),
        onTap: () async {
          await Navigator.push(
            context,
            MaterialPageRoute(
              builder: (_) => Details(db, widget.profile, 'lot', l, null),
            ),
          );
          if (mounted) setState(() {});
        },
      ),
    if (row['archived'] != true)
      action('Добавить партию', () async {
        await editRow(context, db, 'lot', {
          ...fresh(),
          'product': row['id'],
          'unit': row['base'],
        });
      }),
  ];
  @override
  Widget build(BuildContext context) {
    if (!db.unavailable) return details(context);
    return Scaffold(
      appBar: AppBar(title: Text(titles[table]!)),
      body: Center(
        child: TextButton(
          onPressed: busy ? null : () => Navigator.pop(context),
          child: Text('${db.notice} Вернуться к списку для сверки'),
        ),
      ),
    );
  }

  Widget details(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(titles[table]!)),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(18),
        children: [
          Text(
            row['name'] ??
                db
                    .rows('product')
                    .firstWhere((p) => p['id'] == row['product'])['name'],
            style: Theme.of(context).textTheme.headlineMedium,
          ),
          FilledButton(
            onPressed: busy
                ? null
                : () => run(() async {
                    final saved = await editRow(context, db, table, row);
                    if (saved != null) {
                      row = saved;
                      count = row['portions'] ?? 1;
                      events.clear();
                      more = true;
                    }
                  }),
            child: Text(
              table == 'lot' ? 'Изменить остаток или данные' : 'Редактировать',
            ),
          ),
          for (final k in const {
            'description': 'Описание',
            'location': 'Хранение',
            'expiry': 'Годен до',
            'added': 'Добавлено',
            'purchase': 'Куплено',
            'opened': 'Открыто',
            'shop': 'Магазин',
            'category': 'Категория',
            'cuisine': 'Кухня',
            'equipment': 'Техника',
            'meals': 'Приёмы пищи',
            'tags': 'Метки',
            'prep': 'Подготовка, мин',
            'cook': 'Приготовление, мин',
            'active': 'Активное время, мин',
            'allergens': 'Аллергены',
            'note': 'Примечание',
            'source': 'Источник',
          }.entries)
            if ((row[k.key] ?? '') != '') line('${k.value}: ${row[k.key]}'),
          ...switch (table) {
            'recipe' => recipe(),
            'lot' => lot(),
            _ => product(),
          },
          if (table != 'lot') ...[
            action(
              row['archived'] == true ? 'Восстановить' : 'В архив',
              () async {
                row = await db.save(table, {
                  ...row,
                  'archived': row['archived'] != true,
                });
                if (context.mounted) Navigator.pop(context);
              },
            ),
            action('Удалить', () async {
              if (await confirm(
                context,
                'Удалить запись? Связанная история сохранится.',
                'Удалить',
              )) {
                await db.save(table, {
                  ...row,
                  'deleted': true,
                  'favorite': false,
                });
                if (context.mounted) Navigator.pop(context);
              }
            }),
          ],
        ],
      ),
    ),
  );
}
