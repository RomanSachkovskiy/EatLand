import 'package:material_ui/material_ui.dart';

import 'messages.dart';
import 'profile.dart';
import 'repository.dart';

class ProfileEditor extends StatefulWidget {
  const ProfileEditor(this.current, this.repository, {super.key});

  final Snapshot current;
  final ProfileRepository repository;

  @override
  State<ProfileEditor> createState() => _ProfileEditorState();
}

class _ProfileEditorState extends State<ProfileEditor> {
  static const labels = {
    Preference.cuisines: 'Любимые кухни',
    Preference.exclusions: 'Исключённые продукты',
    Preference.allergens: 'Аллергены',
    Preference.appliances: 'Кухонная техника',
    Preference.stores: 'Предпочтительные магазины',
    Preference.goals: 'Пищевые цели',
  };

  static const timeLabels = {
    Limit.dishMinutes: 'На блюдо, мин',
    Limit.dayMinutes: 'В день, мин',
    Limit.weekMinutes: 'В неделю, мин',
    Limit.portions: 'Порции на приём пищи',
    Limit.batchDays: 'На сколько дней готовить за раз',
  };

  final form = GlobalKey<FormState>();
  late final initial = widget.current.profile ?? Profile();
  late final names = [...?initial.members];
  late int memberCount = names.length;
  late final preferences = {
    for (final p in Preference.values)
      p: initial.preferences[p]?.join(', ') ?? '',
  };
  late final none = {
    for (final p in Preference.values)
      if (initial.preferences[p]?.isEmpty == true) p,
  };
  late final limits = {
    for (final l in Limit.values) l: initial.limits[l]?.toString() ?? '',
  };
  late String currency = initial.budget?.currency ?? 'RUB';
  late String amount = initial.budget?.amount ?? '';
  late Units? units = initial.units;
  late Variety? variety = initial.variety;
  late bool? fridge = initial.useFridge;
  bool saving = false;
  String? error;

  void resize(String input) {
    final count = input.isEmpty ? 0 : int.tryParse(input);
    if (count == null || count < 0 || count > 100) return;
    setState(() {
      memberCount = count;
      while (names.length < count) {
        names.add(Member(newLocalId(), null));
      }
    });
  }

  List<String> split(String input) =>
      input.split(',').map((part) => part.trim()).toList();

  Future<void> save() async {
    if (!form.currentState!.validate()) {
      setState(() => error = 'Проверьте выделенные поля');
      return;
    }
    setState(() {
      saving = true;
      error = null;
    });
    try {
      final profile = Profile(
        members: memberCount == 0 ? null : names.take(memberCount).toList(),
        preferences: {
          for (final p in Preference.values)
            if (none.contains(p))
              p: <String>[]
            else if (preferences[p]!.trim().isNotEmpty)
              p: split(preferences[p]!),
        },
        limits: {
          for (final l in Limit.values)
            if (limits[l]!.isNotEmpty) l: int.parse(limits[l]!),
        },
        budget: amount.trim().isEmpty ? null : Budget.parse(amount, currency),
        units: units,
        variety: variety,
        useFridge: fridge,
      );
      final result = await widget.repository.save(widget.current, profile);
      if (mounted) Navigator.pop(context, result);
    } on StorageFailure catch (failure) {
      if (mounted) setState(() => error = storageMessage(failure));
    } on FormatException {
      if (mounted) setState(() => error = 'Проверьте значения полей');
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  Widget choice<T>(
    String label,
    T? value,
    Map<T, String> items,
    ValueChanged<T?> update,
  ) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: Theme.of(context).textTheme.titleMedium),
          Wrap(
            spacing: 8,
            children: [
              for (final key in <T?>[null, ...items.keys])
                ChoiceChip(
                  label: Text(key == null ? 'Не указано' : items[key]!),
                  selected: value == key,
                  onSelected: (_) => setState(() => update(key)),
                ),
            ],
          ),
        ],
      ),
    );
  }

  Widget number(
    String label,
    String value,
    int maximum,
    ValueChanged<String> change,
  ) {
    return TextFormField(
      initialValue: value,
      keyboardType: TextInputType.number,
      decoration: InputDecoration(
        labelText: label,
        helperText: 'От 1 до $maximum',
      ),
      onChanged: change,
      validator: (input) {
        if (input == null || input.isEmpty) return null;
        final n = int.tryParse(input, radix: 10);
        return n == null || n < 1 || n > maximum
            ? 'Введите число от 1 до $maximum'
            : null;
      },
    );
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !saving,
    child: Scaffold(
      appBar: AppBar(title: const Text('Профиль и настройки')),
      body: SafeArea(
        child: AbsorbPointer(
          absorbing: saving,
          child: Form(
            key: form,
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text(
                    'Пустое поле означает «Не указано». Имена необязательны.',
                  ),
                  number(
                    'Количество участников',
                    initial.members?.length.toString() ?? '',
                    100,
                    resize,
                  ),
                  for (final (index, member) in names.take(memberCount).indexed)
                    TextFormField(
                      key: ValueKey(member.id),
                      initialValue: member.name,
                      maxLength: 120,
                      decoration: InputDecoration(
                        labelText: 'Участник ${index + 1}',
                      ),
                      onChanged: (input) {
                        final name = input.trim();
                        names[index] = Member(
                          member.id,
                          name.isEmpty ? null : name,
                        );
                      },
                    ),
                  const SizedBox(height: 20),
                  const Text(
                    'До 100 пунктов через запятую, по 120 символов каждый.',
                  ),
                  for (final p in Preference.values) ...[
                    TextFormField(
                      key: ValueKey(p),
                      initialValue: preferences[p],
                      enabled: !none.contains(p),
                      decoration: InputDecoration(labelText: labels[p]),
                      onChanged: (input) => preferences[p] = input,
                      validator: (input) {
                        if (none.contains(p) ||
                            input == null ||
                            input.trim().isEmpty) {
                          return null;
                        }
                        final list = split(input);
                        final invalid = list.any(
                          (s) => s.isEmpty || s.length > 120,
                        );
                        return list.length > 100 || invalid
                            ? 'Проверьте список и длину пунктов'
                            : null;
                      },
                    ),
                    CheckboxListTile(
                      value: none.contains(p),
                      title: Text('${labels[p]} — нет'),
                      onChanged: (value) => setState(() {
                        if (value == true) {
                          none.add(p);
                        } else {
                          none.remove(p);
                        }
                      }),
                    ),
                  ],
                  TextFormField(
                    initialValue: amount,
                    decoration: const InputDecoration(
                      labelText: 'Бюджет на неделю',
                    ),
                    keyboardType: const TextInputType.numberWithOptions(
                      decimal: true,
                    ),
                    onChanged: (input) => amount = input,
                    validator: (input) {
                      if (input == null || input.trim().isEmpty) return null;
                      try {
                        Budget.parse(input, currency);
                        return null;
                      } on FormatException {
                        return 'Укажите сумму, например 2500,50';
                      }
                    },
                  ),
                  Wrap(
                    spacing: 8,
                    children: [
                      for (final code in Budget.currencies)
                        ChoiceChip(
                          label: Text(code),
                          selected: currency == code,
                          onSelected: (_) => setState(() => currency = code),
                        ),
                    ],
                  ),
                  for (final l in Limit.values)
                    number(
                      timeLabels[l]!,
                      limits[l]!,
                      Profile.maximum(l),
                      (v) => limits[l] = v,
                    ),
                  choice('Разнообразие', variety, const {
                    Variety.familiar: 'Привычное',
                    Variety.balanced: 'Умеренное',
                    Variety.varied: 'Разнообразное',
                  }, (v) => variety = v),
                  choice('Учитывать холодильник', fridge, const {
                    true: 'Да',
                    false: 'Нет',
                  }, (v) => fridge = v),
                  choice('Единицы измерения', units, const {
                    Units.metric: 'Метрические',
                    Units.imperial: 'Имперские',
                  }, (v) => units = v),
                  if (error != null)
                    Semantics(liveRegion: true, child: Text(error!)),
                  FilledButton(
                    onPressed: saving ? null : save,
                    child: Text(saving ? 'Сохранение…' : 'Сохранить'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );
}
