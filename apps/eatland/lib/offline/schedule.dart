import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'forms.dart';
import 'kitchen.dart';
import 'measures.dart';
import 'planning.dart';
import 'profile.dart';

String localDay() => dateKey(DateTime.now());

Future<RowData?> draft(
  BuildContext context,
  String day, {
  RowData? recipe,
  RowData? meal,
  Need? need,
  int? count,
}) => Navigator.push<RowData>(
  context,
  MaterialPageRoute(builder: (_) => _Draft(day, recipe, meal, need, count)),
);

class _Draft extends StatefulWidget {
  const _Draft(this.day, this.recipe, this.meal, this.need, this.count);
  final String day;
  final RowData? recipe, meal;
  final Need? need;
  final int? count;
  @override
  State<_Draft> createState() => _DraftState();
}

class _DraftState extends State<_Draft> {
  late String
  day = widget.day,
  slot = widget.meal?['slot'] ?? slots.first,
  amount = widget.need == null
      ? '${widget.count ?? widget.meal?["portions"] ?? widget.recipe!["portions"]}'
      : '',
  expiry = '',
  price = '';
  bool dirty = false, busy = false;
  String error = '';
  void change(VoidCallback update) => setState(() {
    dirty = true;
    update();
  });
  Widget field(String label, String value, ValueChanged<String> set) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 8),
    child: TextFormField(
      initialValue: value,
      decoration: InputDecoration(
        labelText: label,
        border: const OutlineInputBorder(),
      ),
      onChanged: (v) => change(() => set(v)),
    ),
  );
  Future<void> finish() async {
    if (busy) return;
    final n = widget.need;
    try {
      RowData row;
      if (n == null) {
        if (calendar(day).year < 2 || calendar(day).year > 9998)
          throw const FormatException('Проверьте год');
        final p = int.tryParse(amount);
        if (p == null || p < 1 || p > 1000)
          throw const FormatException('Укажите от 1 до 1000 порций');
        row = {
          ...widget.meal ?? fresh(),
          'version': widget.recipe!['version'],
          'day': day,
          'slot': slot,
          'portions': p,
        }..remove('recipe');
      } else {
        final actual = raw(amount, unit: n.unit);
        calendar(expiry);
        if (expiry.compareTo(localDay()) < 0)
          throw const FormatException('Срок уже истёк');
        row = movement(
          {
            ...fresh(),
            'product': n.id,
            'unit': n.unit,
            'expiry': expiry,
            'source': 'Покупки',
            'purchase': localDay(),
            'added': localDay(),
            'location': locations.first,
            'currency': 'RUB',
            'priceKind': 'Покупка',
            'minor': price.isEmpty ? null : Budget.parse(price, 'RUB').minor,
          },
          'Добавление',
          actual,
        );
        setState(() => busy = true);
        final yes = await confirm(
          context,
          '${n.name} · ${quantity(actual).show()} ${n.unit}\nГоден до $expiry\nДобавить в холодильник?',
          'Подтвердить покупку',
        );
        if (!mounted) return;
        setState(() => busy = false);
        if (!yes) return;
      }
      if (mounted) {
        busy = true;
        Navigator.pop(context, row);
      }
    } on FormatException catch (e) {
      setState(() => error = e.message.isEmpty ? 'Проверьте цену' : e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final n = widget.need;
    return PopScope(
      canPop: !dirty && !busy,
      onPopInvokedWithResult: (done, _) async {
        if (!done &&
            !busy &&
            await confirm(
              context,
              'Отменить несохранённые изменения?',
              'Выйти',
            ) &&
            context.mounted)
          Navigator.pop(context);
      },
      child: Scaffold(
        appBar: AppBar(title: Text(n?.name ?? widget.recipe!['name'])),
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              if (n == null) ...[
                field('Дата · ГГГГ-ММ-ДД', day, (v) => day = v),
                choice(
                  'Приём пищи',
                  slot,
                  slots,
                  (v) => change(() => slot = v),
                ),
                field('Порции', amount, (v) => amount = v),
                const Text('План не меняет остатки.'),
              ] else ...[
                Text(n.summary),
                field('Куплено, ${n.unit}', amount, (v) => amount = v),
                field('Годен до · ГГГГ-ММ-ДД', expiry, (v) => expiry = v),
                field(
                  'Цена всей партии, ₽ · необязательно',
                  price,
                  (v) => price = v,
                ),
              ],
              if (error.isNotEmpty)
                Semantics(liveRegion: true, child: Text(error)),
              const SizedBox(height: 16),
              FilledButton(
                onPressed: busy ? null : finish,
                child: Text(
                  n == null ? 'Сохранить в плане' : 'Проверить покупку',
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Keep calendar selection, never a data snapshot, in the navigation history.
class ScheduleDates {
  ScheduleDates([String? initial]) : day = initial ?? localDay();
  String day;
  late final selected = {day};
}

class Schedule extends StatefulWidget {
  const Schedule(
    this.db,
    this.profile,
    this.revision,
    this.shopping, {
    this.dates,
    this.restore,
    this.openPlan,
    super.key,
  });
  final ScheduleDates? dates;
  final VoidCallback? restore;
  final ValueChanged<String>? openPlan;
  final KitchenRepository db;
  final Profile? profile;
  final int revision;
  final bool shopping;
  @override
  State<Schedule> createState() => _ScheduleState();
}

class _ScheduleState extends State<Schedule> {
  KitchenRepository get db => widget.db;
  String today = localDay();
  late final dates = widget.dates ?? ScheduleDates();
  String get day => dates.day;
  set day(String value) => dates.day = value;
  Set<String> get selected => dates.selected;
  bool stale = false;
  int? epoch;
  String error = '';
  bool busy = false;
  late final Timer timer;
  @override
  void initState() {
    super.initState();
    run(() async {});
    timer = Timer.periodic(const Duration(seconds: 30), (_) {
      if (!busy && today != localDay()) run(() async {});
    });
  }

  @override
  void dispose() {
    timer.cancel();
    super.dispose();
  }

  Future<void> run(Future<void> Function() task) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = '';
      stale = false;
    });
    try {
      await task();
    } catch (e) {
      error = e is FormatException
          ? e.message
          : 'Проверьте результат операции после обновления.';
    }
    if (!mounted) return;
    try {
      today = localDay();
      epoch = await db.load(profileRevision: widget.revision);
      if (db.notice.isNotEmpty) {
        error = db.notice;
      } else if (error.isNotEmpty) {
        error += ' Проверьте обновлённый расчёт и подтвердите заново.';
      }
    } catch (e) {
      epoch = null;
      stale = e is StaleProfile;
      final cause = e is FormatException
          ? e.message
          : 'Не удалось загрузить данные';
      error = {error, db.notice, cause}.where((s) => s.isNotEmpty).join(' ');
    }
    if (mounted) setState(() => busy = false);
  }

  Future<void> write(RowData row, [String action = 'plan']) async {
    if (today != localDay()) {
      throw const FormatException('Дата изменилась.');
    }
    await db.save(
      action == 'buy' ? 'lot' : 'meal',
      row,
      epoch: epoch,
      today: today,
      action: action,
    );
  }

  Future<void> edit([RowData? meal]) async {
    RowData? recipe = meal?['recipe'];
    if (recipe == null) {
      final choices = db
          .rows('recipe')
          .where((r) => r['archived'] != true && r['deleted'] != true);
      if (choices.isEmpty) {
        await editRow(context, db, 'recipe');
        return;
      }
      recipe = await showDialog<RowData>(
        context: context,
        builder: (c) => SimpleDialog(
          title: const Text('Выберите рецепт'),
          children: [
            for (final r in choices)
              SimpleDialogOption(
                onPressed: () => Navigator.pop(c, r),
                child: Text(r['name']),
              ),
            SimpleDialogOption(
              onPressed: () => Navigator.pop(c),
              child: const Text('Отмена'),
            ),
          ],
        ),
      );
    }
    if (!mounted || recipe == null) return;
    final row = await draft(context, day, recipe: recipe, meal: meal);
    if (row == null) return;
    await write(row);
    day = row['day'];
  }

  Future<void> cook(Dish dish) async {
    final m = dish.row, e = dish.estimate;
    final yes = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text('${m["recipe"]["name"]} · порций: ${m["portions"]}'),
        scrollable: true,
        content: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (final n in e.needs) Text(n.summary),
            for (final w in e.warnings) Text(w),
            for (final t in dish.takes) draw(t),
            if (!dish.ready)
              const Text(
                'Списание недоступно. Проверьте запас, состав и ограничения.',
              ),
            for (final (i, s) in (m['recipe']['steps'] as List).indexed)
              Text('${i + 1}. $s'),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(c, false),
            child: const Text('Отмена'),
          ),
          if (dish.ready)
            FilledButton(
              onPressed: () {
                if (ModalRoute.of(c)?.isCurrent == true) Navigator.pop(c, true);
              },
              child: const Text('Подтвердить списание'),
            ),
        ],
      ),
    );
    if (yes == true)
      await write({...m, 'takes': dish.takes}..remove('recipe'), 'cook');
  }

  Widget draw(RowData take) {
    final lot = db.rows('lot').firstWhere((l) => l['id'] == take['id']);
    final product = db
        .rows('product')
        .firstWhere((p) => p['id'] == lot['product']);
    return Text(
      '${product["name"]} · партия ${take["id"].toString().substring(0, 8)} до ${lot["expiry"]} · списать ${quantity(take["amount"]).show()} ${lot["unit"]}',
    );
  }

  Widget card(Dish d) {
    final m = d.row;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${m["slot"]} · ${m["recipe"]["name"]}',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            Text(
              'Порций: ${m["portions"]} · версия ${m["version"].toString().substring(0, 8)}',
            ),
            if (m['status'] == 'cook')
              const Text('Приготовлено')
            else ...[
              Text(d.estimate.status),
              for (final w in d.estimate.warnings) Text(w),
              Wrap(
                children: [
                  FilledButton(
                    onPressed: () => run(() => cook(d)),
                    child: Text(
                      'Готовить',
                      semanticsLabel:
                          'Готовить\n${m["slot"]} · ${m["recipe"]["name"]}',
                    ),
                  ),
                  TextButton(
                    onPressed: () => run(() => edit(m)),
                    child: const Text('Изменить или перенести'),
                  ),
                  TextButton(
                    onPressed: () => run(() async {
                      if (await confirm(
                        context,
                        'Убрать блюдо из плана?',
                        'Удалить',
                      ))
                        await write({...m}..remove('recipe'), 'delete');
                    }),
                    child: const Text('Удалить блюдо'),
                  ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }

  void go(String value) {
    if (calendar(value).year >= 2 && calendar(value).year <= 9998)
      setState(() => day = value);
  }

  Widget calendarBar() {
    final monday = shift(day, 1 - calendar(day).weekday);
    return Column(
      children: [
        Wrap(
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            IconButton(
              tooltip: 'Предыдущая неделя',
              onPressed: () => go(shift(day, -7)),
              icon: const Icon(Icons.chevron_left),
            ),
            TextButton(
              onPressed: () => go(today),
              child: const Text('Сегодня'),
            ),
            IconButton(
              tooltip: 'Следующая неделя',
              onPressed: () => go(shift(day, 7)),
              icon: const Icon(Icons.chevron_right),
            ),
            IconButton(
              tooltip: 'Обновить',
              onPressed: () => run(() async {}),
              icon: const Icon(Icons.refresh),
            ),
          ],
        ),
        Wrap(children: [for (int i = 0; i < 7; i++) chip(shift(monday, i), i)]),
        Wrap(
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            IconButton(
              tooltip: 'Предыдущий день',
              onPressed: () => go(shift(day, -1)),
              icon: const Icon(Icons.arrow_back),
            ),
            Text(day),
            IconButton(
              tooltip: 'Следующий день',
              onPressed: () => go(shift(day, 1)),
              icon: const Icon(Icons.arrow_forward),
            ),
          ],
        ),
      ],
    );
  }

  Widget chip(String value, int i) {
    const labels = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'];
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 2),
      child: FilterChip(
        tooltip: value,
        label: Text(
          '${labels[i]} ${value.substring(8)}',
          semanticsLabel: '${labels[i]}, $value',
        ),
        selected: widget.shopping ? selected.contains(value) : value == day,
        onSelected: (on) => setState(() {
          day = value;
          if (widget.shopping) {
            if (on) {
              selected.add(value);
            } else {
              selected.remove(value);
            }
          }
        }),
      ),
    );
  }

  List<Widget> shopping(Menu menu) => [
    Text('Дни готовки: ${(selected.toList()..sort()).join(", ")}'),
    OutlinedButton(
      onPressed: () => setState(() {
        selected.clear();
        selected.add(day);
      }),
      child: const Text('Только текущий день'),
    ),
    for (final w in menu.totals.warnings) Text(w),
    if (selected.isEmpty)
      const Text('Выберите дни в календаре')
    else if (menu.dishes.isEmpty) ...[
      const Text('Нет запланированных блюд'),
      const Text('Добавьте блюдо в план, чтобы рассчитать покупки.'),
      if (widget.openPlan != null)
        FilledButton(
          onPressed: () => widget.openPlan!(
            selected.contains(day) ? day : (selected.toList()..sort()).first,
          ),
          child: const Text('Перейти к плану'),
        ),
    ] else if (menu.shopping.isEmpty && menu.restricted.isEmpty)
      Text(
        menu.dishes.every((d) => d.row['status'] == 'cook')
            ? 'Все блюда приготовлены. Покупки не нужны.'
            : 'Нет обязательных покупок. Проверьте состав блюд в плане.',
      )
    else if (menu.shopping.isNotEmpty &&
        !menu.shopping.any((n) => n.deficit.positive))
      const Text('Покупки не нужны'),
    if (menu.shopping.any((n) => n.deficit.positive))
      const Text(
        'Расчёт для выбранных дней: по одной новой партии на строку. '
        'Срок каждой — до последнего дня готовки включительно или позже. '
        'По сроку и ID они идут после всех имеющихся партий. '
        'При другом порядке или частичной покупке проверьте пересчёт.',
      ),
    for (final n in menu.shopping)
      Card(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(n.summary),
              if (n.deficit.positive && (n.deficit * Q(scale)).d != BigInt.one)
                Text('Точный дефицит: ${n.deficit.n}/${n.deficit.d} ${n.unit}'),
              if (n.exceedsLot)
                const Text(
                  'Превышен размер партии. Покупайте по частям с пересчётом.',
                )
              else if (n.deficit.positive && n.conservative)
                Text(
                  'С запасом: ${n.purchase.show()} ${n.unit}. '
                  'Порядок новых партий неизвестен. Возможен излишек.',
                )
              else if (n.deficit.positive)
                Text('Купить минимум: ${n.purchase.show()} ${n.unit}'),
              if (n.reasons.contains('нет коэффициента'))
                const Text('Для пересчёта нужна плотность или масса штуки.'),
              if (n.deficit.positive)
                FilledButton(
                  onPressed: () => run(() async {
                    final row = await draft(context, day, need: n);
                    if (row != null) await write(row, 'buy');
                  }),
                  child: Text(
                    'Внести покупку',
                    semanticsLabel: 'Внести покупку\n${n.summary}',
                  ),
                ),
            ],
          ),
        ),
      ),
    if (menu.restricted.isNotEmpty) ...[
      const Divider(),
      const Text(
        'Исключено из покупок из-за ограничений блюда. Запасы не распределены. Проверьте состав в плане.',
      ),
      for (final n in menu.restricted)
        Text('${n.name} · исключено ${n.required.show()} ${n.unit}'),
    ],
  ];
  @override
  Widget build(BuildContext context) {
    if (busy) return const Center(child: Text('Обновляем план…'));
    if (epoch == null || db.unavailable)
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Semantics(liveRegion: true, child: Text(error)),
          FilledButton(
            onPressed: stale && widget.restore != null
                ? widget.restore
                : () => run(() async {}),
            child: const Text('Повторить чтение'),
          ),
        ],
      );
    final hasRecipes = db
        .rows('recipe')
        .any((r) => r['archived'] != true && r['deleted'] != true);
    final menu = Menu(
      db
          .rows('meal')
          .where(
            (m) =>
                widget.shopping ? selected.contains(m['day']) : day == m['day'],
          ),
      db.rows('lot'),
      today,
      widget.profile,
      products: db.rows('product'),
    );
    final e = menu.totals;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text(
          widget.shopping ? 'Покупки' : 'План питания',
          style: Theme.of(context).textTheme.headlineSmall,
        ),
        if (error.isNotEmpty) Semantics(liveRegion: true, child: Text(error)),
        calendarBar(),
        if (widget.shopping)
          ...shopping(menu)
        else ...[
          if (!hasRecipes)
            const Text(
              'Для нового блюда нужен личный рецепт. '
              'После сохранения вернитесь к выбранной дате.',
            ),
          FilledButton.icon(
            onPressed: () => run(() => edit()),
            icon: const Icon(Icons.add),
            label: Text(hasRecipes ? 'Добавить блюдо' : 'Создать рецепт'),
          ),
          if (menu.dishes.isEmpty)
            const Text('На этот день блюд пока нет')
          else ...[
            const SizedBox(height: 12),
            Text(
              [
                for (final k in nutrients)
                  '$k: ${e.known.contains(k) ? e.totals[k]!.show(2) : "неизвестно"}${e.known.contains(k) && e.missing[k]!.isNotEmpty ? " (частично)" : ""}',
              ].join(' · '),
            ),
            Text(e.price(Q(1))),
            for (final d in menu.dishes) card(d),
          ],
        ],
      ],
    );
  }
}
