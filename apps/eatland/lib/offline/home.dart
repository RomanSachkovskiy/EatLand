import 'builtin.dart';
import 'schedule.dart';
import 'catalog.dart';
import 'kitchen.dart';

import 'package:material_ui/material_ui.dart';

import '../public_api.dart';
import 'editor.dart';
import 'messages.dart';
import 'profile.dart';
import 'repository.dart';

class OfflineApp extends StatelessWidget {
  const OfflineApp({
    super.key,
    required this.repository,
    required this.backend,
  });

  final LocalRepository repository;
  final BackendProbe backend;

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'EatLand',
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xff26734f))
          .copyWith(secondary: const Color(0xff007870)),
      scaffoldBackgroundColor: const Color(0xfffffaef),
    ),
    home: _Shell(repository, backend),
  );
}

class _Shell extends StatefulWidget {
  const _Shell(this.repository, this.backend);

  final LocalRepository repository;
  final BackendProbe backend;

  @override
  State<_Shell> createState() => _ShellState();
}

class _ShellState extends State<_Shell> {
  static const destinations = [
    ('Главная', Icons.home_outlined),
    ('План питания', Icons.calendar_month_outlined),
    ('Рецепты', Icons.menu_book_outlined),
    ('Холодильник', Icons.kitchen_outlined),
    ('Покупки', Icons.shopping_cart_outlined),
    ('Профиль', Icons.person_outline),
    ('Продукты', Icons.eco_outlined),
    ('Каталог', Icons.library_books_outlined),
  ];

  Snapshot? guest;
  KitchenRepository? kitchen;
  StorageFailure? failure;
  bool busy = true;
  int page = 0;
  var dates = ScheduleDates();
  final history = <LocalHistoryEntry>[];

  void navigate(int next, {String? day}) {
    if (busy || next == page) return;
    final previous = page;
    final saved = dates;
    final entry = LocalHistoryEntry(
      onRemove: () {
        if (!mounted || history.isEmpty) return;
        setState(() {
          history.removeLast();
          page = previous;
          dates = saved;
        });
      },
    );
    ModalRoute.of(context)!.addLocalHistoryEntry(entry);
    setState(() {
      history.add(entry);
      page = next;
      dates = ScheduleDates(day);
    });
  }

  void clearHistory() {
    final entries = history.toList();
    history.clear();
    for (final entry in entries.reversed) {
      entry.remove();
    }
    dates = ScheduleDates();
  }

  bool limitedGuest = false;
  bool probing = false;
  BackendState? status;

  @override
  void initState() {
    super.initState();
    _load(false);
  }

  Future<void> _load(bool create) async {
    setState(() => busy = true);
    try {
      final result = create
          ? await widget.repository.enter()
          : await widget.repository.restore();
      if (mounted) {
        setState(() {
          if (result?.guest != guest?.guest) {
            if (guest != null) {
              clearHistory();
              page = 0;
            }
            kitchen = result == null ? null : KitchenRepository(result.guest);
          }
          guest = result;
          failure = null;
          limitedGuest = false;
        });
      }
    } on StorageFailure catch (error) {
      if (mounted) setState(() => failure = error);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> _probe() async {
    setState(() => probing = true);
    BackendState result;
    try {
      result = await widget.backend.check().timeout(const Duration(seconds: 5));
    } catch (_) {
      result = BackendState.error;
    }
    if (!mounted) return;
    setState(() {
      probing = false;
      status = result;
    });
  }

  Future<void> _reset() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Удалить все локальные данные?'),
        content: const Text(
          'Профиль, рецепты, продукты, остатки, план, историю, настройки и ключи будут удалены с этого устройства. '
          'Отменить действие нельзя.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Отмена'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Удалить навсегда'),
          ),
        ],
      ),
    );
    if (!mounted || confirmed != true) return;
    setState(() => busy = true);
    try {
      await widget.repository.reset(guest?.guest, confirmed: true);
      if (!mounted) return;
      setState(() {
        clearHistory();
        guest = null;
        kitchen = null;
        failure = null;
        limitedGuest = false;
        page = 0;
      });
      await _load(false);
    } on StorageFailure catch (error) {
      if (mounted) setState(() => failure = error);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> _edit() async {
    final result = await Navigator.push<Snapshot>(
      context,
      MaterialPageRoute(
        builder: (_) => ProfileEditor(guest!, widget.repository),
      ),
    );
    if (!mounted) return;
    if (result != null) {
      setState(() => guest = result);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Профиль сохранён на устройстве')),
      );
    } else {
      await _load(false);
    }
  }

  Widget _body() {
    if (busy) {
      return const Center(
        child: CircularProgressIndicator(semanticsLabel: 'Открываем данные'),
      );
    }
    if (page == 7) return BuiltInCatalog(() => navigate(2));
    if (guest != null && failure == null && [2, 3, 6].contains(page)) {
      return Catalog(
        kitchen!,
        guest!.profile,
        const {2: "recipe", 3: "lot", 6: "product"}[page]!,
        revision: guest!.revision,
        restore: () => _load(false),
        openSection: (kind) =>
            navigate(const {'recipe': 2, 'lot': 3, 'product': 6}[kind]!),
        key: ValueKey((page, guest!.guest, guest!.revision)),
      );
    }
    if (guest != null && failure == null && (page == 1 || page == 4)) {
      return Schedule(
        kitchen!,
        guest!.profile,
        guest!.revision,
        page == 4,
        dates: dates,
        restore: () => _load(false),
        openPlan: (day) => navigate(1, day: day),
        key: ValueKey((page, guest!.guest, guest!.revision)),
      );
    }
    if ([1, 2, 3, 4, 6].contains(page)) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: failure == null
              ? FilledButton(
                  onPressed: () => _load(true),
                  child: const Text('Продолжить как гость'),
                )
              : SingleChildScrollView(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Text('Раздел пока недоступен.'),
                      Text(storageMessage(failure!)),
                      OutlinedButton(
                        onPressed: () => _load(false),
                        child: const Text('Повторить открытие'),
                      ),
                    ],
                  ),
                ),
        ),
      );
    }
    if (page != 0 && page != 5) {
      return const Center(
        child: Padding(
          padding: EdgeInsets.all(24),
          child: Text(
            'Этот раздел пока недоступен. Он появится в следующих версиях.',
          ),
        ),
      );
    }
    final profile = guest?.profile;
    final backend = widget.backend;
    final unavailable = backend is PublicApiProbe && backend.origin == null;
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        Text(
          page == 5 ? 'Профиль' : 'Главная',
          style: Theme.of(context).textTheme.headlineMedium,
        ),
        const SizedBox(height: 16),
        const Text('Гостевой режим работает без интернета и регистрации.'),
        const SizedBox(height: 12),
        if (failure != null) ...[
          if (failure == StorageFailure.unavailable && !limitedGuest)
            FilledButton(
              onPressed: () => setState(() => limitedGuest = true),
              child: const Text('Продолжить как гость'),
            ),
          if (limitedGuest) const Text('Гость · только просмотр'),
          Text(storageMessage(failure!)),
          OutlinedButton(
            onPressed: () => _load(false),
            child: const Text('Повторить открытие'),
          ),
        ] else if (guest == null)
          FilledButton(
            onPressed: () => _load(true),
            child: const Text('Продолжить как гость'),
          )
        else ...[
          const Text('Данные профиля зашифрованы на этом устройстве.'),
          const SizedBox(height: 12),
          if (profile == null)
            const Text('Настройте профиль для своей семьи.')
          else ...[
            Text('Участники: ${profile.members?.length ?? 'не указано'}'),
            Text('Порции: ${profile.limits[Limit.portions] ?? 'не указано'}'),
            if (profile.budget case final budget?)
              Text('Бюджет на неделю: ${budget.amount} ${budget.currency}'),
          ],
          FilledButton(
            onPressed: _edit,
            child: Text(
              profile == null ? 'Создать профиль' : 'Изменить профиль',
            ),
          ),
        ],
        if (page == 0) ...[
          const Divider(height: 40),
          Text('Онлайн-сервисы', style: Theme.of(context).textTheme.titleLarge),
          Text(switch (unavailable ? BackendState.unavailable : status) {
            BackendState.available => 'Сервер доступен',
            BackendState.unavailable => 'Сервер недоступен',
            BackendState.error => 'Не удалось подключиться',
            BackendState.synthetic => 'Тестовый режим',
            null => 'Подключение по запросу',
          }),
          OutlinedButton(
            onPressed: probing ? null : _probe,
            child: Text(probing ? 'Проверяем…' : 'Проверить подключение'),
          ),
        ],
        if (guest != null || (failure != null && page == 5)) ...[
          if (failure != StorageFailure.unavailable)
            const Text(
              'Удаление приложения или потеря устройства приведёт к потере данных.',
            ),
          TextButton(
            onPressed: _reset,
            child: const Text('Удалить локальные данные'),
          ),
        ],
      ],
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('EatLand'),
      actions: [
        if (history.isNotEmpty)
          BackButton(onPressed: () => Navigator.maybePop(context)),
      ],
      leading: Builder(
        builder: (context) => IconButton(
          tooltip: 'Разделы',
          icon: const Icon(Icons.menu),
          onPressed: Scaffold.of(context).openDrawer,
        ),
      ),
    ),
    drawer: Drawer(
      child: SafeArea(
        child: ListView(
          children: [
            for (final (index, item) in destinations.indexed)
              ListTile(
                selected: page == index,
                leading: Icon(
                  item.$2,
                  color: Theme.of(context).colorScheme.secondary,
                ),
                title: Text(item.$1),
                onTap: () {
                  Navigator.pop(context);
                  navigate(index);
                },
              ),
          ],
        ),
      ),
    ),
    body: SafeArea(child: _body()),
  );
}
