import 'package:material_ui/material_ui.dart';

import 'profile.dart';
import 'kitchen.dart';
import 'measures.dart';

const locations = ['Холодильник', 'Морозильник', 'Шкаф или кладовая', 'Другое'];
const titles = {
  'product': 'Продукт',
  'recipe': 'Рецепт',
  'lot': 'Партия',
  'item': 'Ингредиент',
  'setting': 'Сроки годности',
};
Future<bool> confirm(BuildContext context, String title, String action) async =>
    await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text(title),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(c, false),
            child: const Text('Отмена'),
          ),
          FilledButton(
            onPressed: () {
              if (ModalRoute.of(c)?.isCurrent == true) Navigator.pop(c, true);
            },
            child: Text(action),
          ),
        ],
      ),
    ) ??
    false;

Widget choice(
  String label,
  String current,
  Iterable<String> values,
  ValueChanged<String> select,
) => Padding(
  padding: const EdgeInsets.symmetric(vertical: 6),
  child: DropdownButtonFormField<String>(
    key: ValueKey('$label:$current'),
    initialValue: current,
    isExpanded: true,
    decoration: InputDecoration(
      labelText: label,
      border: const OutlineInputBorder(),
    ),
    items: [
      for (final v in values)
        DropdownMenuItem(
          value: v,
          child: Text(v, overflow: TextOverflow.ellipsis),
        ),
    ],
    onChanged: (v) {
      if (v != null) select(v);
    },
  ),
);

Future<RowData?> editRow(
  BuildContext context,
  KitchenRepository db,
  String table, [
  RowData? row,
]) => Navigator.push<RowData>(
  context,
  MaterialPageRoute(builder: (_) => RecordForm(db, table, row)),
);

class RecordForm extends StatefulWidget {
  const RecordForm(this.db, this.table, this.original, {super.key});
  final KitchenRepository db;
  final String table;
  final RowData? original;
  @override
  State<RecordForm> createState() => _RecordFormState();
}

class _RecordFormState extends State<RecordForm> {
  late final RowData data = cloneRow(widget.original ?? fresh());
  late final bool existing = data['rev'] > 0;
  final inputs = <String, String>{};
  bool busy = false, dirty = false;
  String? error;
  KitchenRepository get db => widget.db;
  String get table => widget.table;
  List get items => data['items'];
  List get steps => data['steps'];
  RowData? get product =>
      db.rows('product').where((p) => p['id'] == data['product']).firstOrNull;
  @override
  void initState() {
    super.initState();
    data['source'] ??= 'Вручную';
    switch (table) {
      case 'product':
        data['base'] ??= 'г';
        data['allowed'] ??= [data['base']];
        data['custom'] = true;
        inputs['basis'] = data['basis'] == null
            ? '100'
            : quantity(data['basis']).show();
        for (final key in [...nutrients, 'density', 'piece']) {
          inputs[key] = data[key] == null ? '' : quantity(data[key]).show();
        }
      case 'recipe':
        data['items'] ??= [];
        data['steps'] ??= [''];
        data['portions'] ??= 1;
        inputs['yield'] = data['yield'] == null
            ? ''
            : quantity(data['yield']).show();
      case 'lot':
        data['location'] ??= locations.first;
        data['currency'] ??= 'RUB';
        data['priceKind'] ??= 'Покупка';
        data['added'] ??= dateKey(DateTime.now());
        inputs['price'] = data['minor'] == null
            ? ''
            : Budget(data['minor'], data['currency']).amount;
        inputs['action'] = existing ? 'Расход' : 'Добавление';
      case 'item':
        if (data['amount'] != null)
          inputs['amount'] = quantity(data['amount']).show();
      case 'setting':
        data['days'] ??= 3;
    }
  }

  void change(VoidCallback action) => setState(() {
    dirty = true;
    action();
  });
  Widget field(
    String key,
    String label, {
    bool numeric = false,
    int lines = 1,
    bool temp = false,
  }) {
    final Map target = temp ? inputs : data;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 7),
      child: TextFormField(
        key: ValueKey(key),
        initialValue: target[key]?.toString() ?? '',
        maxLines: lines,
        maxLength: lines == 1 ? 120 : 1500,
        keyboardType: numeric
            ? const TextInputType.numberWithOptions(decimal: true)
            : TextInputType.text,
        decoration: InputDecoration(
          labelText: label,
          counterText: '',
          border: const OutlineInputBorder(),
        ),
        onChanged: (s) {
          if (!dirty) setState(() => dirty = true);
          target[key] = s.trim();
        },
      ),
    );
  }

  Widget select(String key, String label, List<String> options) =>
      choice(label, data[key], options, (s) => change(() => data[key] = s));
  Widget flag(String key, String label) => SwitchListTile(
    contentPadding: EdgeInsets.zero,
    title: Text(label),
    value: data[key] == true,
    onChanged: (v) => change(() => data[key] = v),
  );
  Widget heading(String text) => Padding(
    padding: const EdgeInsets.only(top: 18, bottom: 8),
    child: Text(text, style: Theme.of(context).textTheme.titleMedium),
  );
  Future<void> pick() async {
    String query = '';
    final result = await showModalBottomSheet<RowData>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (c) => StatefulBuilder(
        builder: (c, refresh) {
          final list = db
              .rows('product')
              .where(
                (p) =>
                    p['deleted'] != true &&
                    p['archived'] != true &&
                    p['normalized'].contains(norm(query)),
              )
              .toList();
          return FractionallySizedBox(
            heightFactor: .82,
            child: Padding(
              padding: EdgeInsets.fromLTRB(
                16,
                16,
                16,
                MediaQuery.viewInsetsOf(c).bottom,
              ),
              child: Column(
                children: [
                  TextField(
                    decoration: const InputDecoration(
                      labelText: 'Найти продукт',
                    ),
                    onChanged: (s) => refresh(() => query = s),
                  ),
                  TextButton.icon(
                    icon: const Icon(Icons.add),
                    label: const Text('Создать продукт'),
                    onPressed: () async {
                      final row = await editRow(c, db, 'product');
                      if (c.mounted && row != null) Navigator.pop(c, row);
                    },
                  ),
                  Expanded(
                    child: ListView.builder(
                      itemCount: list.length,
                      itemBuilder: (_, i) => ListTile(
                        title: Text(list[i]['name']),
                        subtitle: Text(
                          '${list[i]["category"] ?? ""} · ${list[i]["base"]}',
                        ),
                        onTap: () => Navigator.pop(c, list[i]),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
    if (mounted && result != null)
      change(() {
        data['product'] = result['id'];
        data['unit'] = result['base'];
        data['facts'] = result;
      });
  }

  List<Widget> productFields() => [
    field('name', 'Название *'),
    field('category', 'Категория'),
    choice(
      'Базовая единица',
      data['base'],
      units,
      (v) => change(() {
        data['base'] = v;
        if (!data['allowed'].contains(v)) data['allowed'].add(v);
      }),
    ),
    heading('Допустимые единицы'),
    Wrap(
      spacing: 6,
      children: [
        for (final u in units)
          FilterChip(
            label: Text(u),
            selected: data['allowed'].contains(u),
            onSelected: u == data['base']
                ? null
                : (v) => change(() {
                    if (v) {
                      data['allowed'].add(u);
                    } else {
                      data['allowed'].remove(u);
                    }
                  }),
          ),
      ],
    ),
    field('density', 'Плотность, г/мл', numeric: true, temp: true),
    field('piece', 'Масса штуки, г', numeric: true, temp: true),
    heading('Пищевая ценность'),
    const Text('Оставьте неизвестные значения пустыми.'),
    field(
      'basis',
      'На количество (${data["base"]}) *',
      numeric: true,
      temp: true,
    ),
    for (final n in nutrients)
      field(
        n,
        n == 'ккал' ? 'Энергия, ккал' : '$n, г',
        numeric: true,
        temp: true,
      ),
    field('allergens', 'Аллергены через запятую'),
    flag('known', 'Состав проверен'),
  ];
  Widget ordered(List list, int i, Widget content) => Card(
    key: ObjectKey(list[i] is Map ? list[i] : stepKeys[i]),
    child: Padding(
      padding: const EdgeInsets.all(8),
      child: Column(
        children: [
          content,
          Wrap(
            children: [
              for (final d in [-1, 1])
                IconButton(
                  tooltip: d == -1 ? 'Выше' : 'Ниже',
                  icon: Icon(
                    d == -1 ? Icons.arrow_upward : Icons.arrow_downward,
                  ),
                  onPressed: i + d < 0 || i + d >= list.length
                      ? null
                      : () => change(() {
                          list.insert(i + d, list.removeAt(i));
                          if (list == steps)
                            stepKeys.insert(i + d, stepKeys.removeAt(i));
                        }),
                ),
              IconButton(
                tooltip: 'Убрать',
                icon: const Icon(Icons.delete_outline),
                onPressed: () => change(() {
                  list.removeAt(i);
                  if (list == steps) stepKeys.removeAt(i);
                }),
              ),
            ],
          ),
        ],
      ),
    ),
  );
  late final stepKeys = List<Object>.generate(
    steps.length,
    (_) => Object(),
    growable: true,
  );
  Future<void> ingredient([int? i]) async {
    final row = await editRow(context, db, 'item', i == null ? null : items[i]);
    if (row != null && mounted)
      change(() {
        if (i == null) {
          items.add(row);
        } else {
          items[i] = row;
        }
      });
  }

  List<Widget> recipeFields() => [
    field('name', 'Название *'),
    field('portions', 'Количество порций *', numeric: true),
    heading('Ингредиенты'),
    for (int i = 0; i < items.length; i++)
      ordered(
        items,
        i,
        ListTile(
          title: Text(items[i]['facts']['name']),
          subtitle: Text(
            '${quantity(items[i]["amount"]).show()} ${items[i]["unit"]}',
          ),
          onTap: () => ingredient(i),
        ),
      ),
    OutlinedButton(
      onPressed: () => ingredient(),
      child: const Text('Добавить ингредиент'),
    ),
    heading('Приготовление'),
    for (int i = 0; i < steps.length; i++)
      ordered(
        steps,
        i,
        TextFormField(
          initialValue: steps[i],
          maxLines: 3,
          maxLength: 1500,
          decoration: InputDecoration(labelText: 'Шаг ${i + 1}'),
          onChanged: (s) {
            if (!dirty) setState(() => dirty = true);
            steps[i] = s.trim();
          },
        ),
      ),
    OutlinedButton(
      onPressed: () => change(() {
        stepKeys.add(Object());
        steps.add('');
      }),
      child: const Text('Добавить шаг'),
    ),
    field('description', 'Описание', lines: 3),
    field('yield', 'Выход блюда, г', numeric: true, temp: true),
    field('prep', 'Подготовка, мин', numeric: true),
    field('cook', 'Приготовление, мин', numeric: true),
    field('active', 'Активное время, мин', numeric: true),
    field('category', 'Категория'),
    field('meals', 'Приёмы пищи'),
    field('cuisine', 'Кухня'),
    field('equipment', 'Оборудование через запятую'),
    field('tags', 'Метки'),
  ];
  List<Widget> amountFields() {
    final RowData? p = data['facts'] ?? product;
    final allowed = <String>{
      ...?((p?['allowed'] as List?)?.cast<String>()),
      if (data['unit'] != null) data['unit'],
    };
    return [
      if (!existing)
        OutlinedButton(
          onPressed: pick,
          child: Text(p?['name'] ?? 'Выбрать продукт *'),
        )
      else
        Text(p?['name'] ?? 'Продукт'),
      if (table == 'lot' && existing)
        choice(
          'Операция',
          inputs['action']!,
          ['Расход', 'Пополнение', 'Порча', 'Корректировка'],
          (v) => change(() {
            inputs['action'] = v;
            if (v == 'Корректировка') {
              inputs['amount'] = quantity(data['remaining']).show();
            } else {
              inputs.remove('amount');
            }
          }),
        ),
      KeyedSubtree(
        key: ValueKey(inputs['action']),
        child: field(
          'amount',
          inputs['action'] == 'Корректировка'
              ? 'Новый остаток *'
              : 'Количество *',
          numeric: true,
          temp: true,
        ),
      ),
      if (p != null && !existing)
        select('unit', 'Единица', allowed.toList())
      else if (existing)
        Text('Остаток: ${quantity(data["remaining"]).show()} ${data["unit"]}'),
      if (table == 'item') field('label', 'Название в рецепте'),
      if (inputs['action'] == 'Пополнение')
        const Text(
          'Пополняйте только ту же партию с той же ценой за единицу и сроком. Для другой покупки создайте новую партию.',
        ),
      if (table == 'item')
        flag('optional', 'Необязательный ингредиент')
      else ...[
        select('location', 'Где хранится', locations),
        const Text(
          'Даты в формате ГГГГ-ММ-ДД. Неизвестные даты оставьте пустыми.',
        ),
        field('expiry', 'Годен до'),
        field('purchase', 'Покупка'),
        field('opened', 'Открытие'),
        field('price', 'Цена исходной партии', numeric: true, temp: true),
        select('currency', 'Валюта', Budget.currencies),
        select('priceKind', 'Источник цены', ['Покупка', 'Оценка']),
        field('shop', 'Магазин'),
      ],
    ];
  }

  int number(String key, int max, {int min = 0}) {
    final n = int.tryParse('${data[key]}');
    if (n == null || n < min || n > max)
      throw FormatException('Введите целое число от $min до $max');
    return n;
  }

  Future<RowData?> prepare() async {
    if (['recipe', 'product'].contains(table)) {
      final name = norm(data['name'] ?? '');
      if (name.isEmpty) throw const FormatException('Укажите название');
      data['normalized'] = name;
    }
    switch (table) {
      case 'product':
        final same = db
            .rows('product')
            .where(
              (p) =>
                  p['id'] != data['id'] &&
                  p['normalized'] == data['normalized'] &&
                  p['deleted'] != true,
            )
            .firstOrNull;
        if (same != null) {
          final separate = await showDialog<bool>(
            context: context,
            builder: (c) => AlertDialog(
              title: Text('Уже есть «${same["name"]}»'),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(c, false),
                  child: const Text('Выбрать существующий'),
                ),
                FilledButton(
                  onPressed: () {
                    if (ModalRoute.of(c)?.isCurrent == true)
                      Navigator.pop(c, true);
                  },
                  child: const Text('Сохранить отдельно'),
                ),
              ],
            ),
          );
          if (separate != true) {
            if (mounted && separate == false) Navigator.pop(context, same);
            return null;
          }
        }
        data['basis'] = raw(inputs['basis']!, unit: data['base']);
        for (final k in ['density', 'piece', ...nutrients]) {
          data[k] = inputs[k] == ''
              ? null
              : raw(inputs[k]!, zero: nutrients.contains(k));
        }
      case 'recipe':
        data['portions'] = number('portions', 1000, min: 1);
        data['yield'] = inputs['yield'] == '' ? null : raw(inputs['yield']!);
        for (final key in ['prep', 'cook', 'active']) {
          data[key] = (data[key] ?? '') == '' ? null : number(key, 1440);
        }
        if (items.isEmpty || steps.isEmpty || steps.contains(''))
          throw const FormatException('Добавьте ингредиенты и заполните шаги');
      case 'item':
      case 'lot':
        if (data['product'] == null)
          throw const FormatException('Выберите продукт');
        final amount = raw(
          inputs['amount'] ?? '',
          unit: data['unit'],
          zero: inputs['action'] == 'Корректировка',
        );
        if (table == 'item') {
          data['amount'] = amount;
          return data;
        }
        data.remove('facts');
        for (final k in ['expiry', 'purchase', 'opened']) {
          if ((data[k] ?? '') != '') calendar(data[k]);
        }
        if (inputs['action'] == 'Пополнение' &&
            [
              'expiry',
              'location',
              'shop',
              'source',
              'purchase',
              'opened',
              'priceKind',
              'currency',
            ].any((k) => (data[k] ?? '') != (widget.original![k] ?? '')))
          throw const FormatException(
            'Другие условия — добавьте отдельную партию',
          );
        data['minor'] = inputs['price'] == ''
            ? null
            : Budget.parse(inputs['price']!, data['currency']).minor;
        if (inputs['action'] == 'Пополнение' &&
            data['minor'] != widget.original!['minor'])
          throw const FormatException(
            'Другая цена — добавьте отдельную партию',
          );
        return movement(data, inputs['action']!, amount);
      case 'setting':
        data['days'] = number('days', 365);
    }
    return data;
  }

  Future<void> save() async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final row = await prepare();
      if (row == null || !mounted) return;
      final result = table == 'item'
          ? row
          : await db.save(table, row, edit: table == 'recipe');
      if (mounted) Navigator.pop(context, result);
    } on FormatException catch (e) {
      error = e.message.isEmpty ? 'Проверьте цену' : e.message;
    } catch (_) {
      error = 'Сохранение недоступно. Повторите попытку.';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !dirty && !busy,
    onPopInvokedWithResult: (popped, _) async {
      if (popped || busy) return;
      if (await confirm(
            context,
            'Отменить несохранённые изменения?',
            'Выйти',
          ) &&
          context.mounted)
        Navigator.pop(context);
    },
    child: Scaffold(
      appBar: AppBar(title: Text(titles[table]!)),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    ...switch (table) {
                      'product' => productFields(),
                      'recipe' => recipeFields(),
                      'setting' => [
                        field('days', 'Предупреждать за дней', numeric: true),
                      ],
                      _ => amountFields(),
                    },
                    if (table != 'setting')
                      field('note', 'Примечание', lines: 2),
                    if (!['item', 'setting'].contains(table))
                      field('source', 'Источник'),
                  ],
                ),
              ),
            ),
            if (error != null)
              Text(
                error!,
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
            Padding(
              padding: const EdgeInsets.all(12),
              child: SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: busy ? null : save,
                  child: Text(busy ? 'Сохранение…' : 'Сохранить'),
                ),
              ),
            ),
          ],
        ),
      ),
    ),
  );
}
