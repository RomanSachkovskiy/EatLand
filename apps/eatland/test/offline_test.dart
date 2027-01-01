import 'dart:async';
import 'dart:convert';

import 'package:eatland/offline/channel.dart';
import 'package:eatland/offline/planning.dart';
import 'package:eatland/offline/schedule.dart';
import 'package:eatland/offline/home.dart';
import 'package:eatland/offline/profile.dart';
import 'package:eatland/offline/repository.dart';
import 'package:eatland/public_api.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

class MemoryDatabase implements LocalDatabase {
  StoredGuest? row;
  StorageFailure? failure;

  @override
  Future<StoredGuest?> open({required bool create}) async {
    if (failure case final problem?) throw problem;
    if (create) row ??= (guest: newLocalId(), revision: 0, payload: null);
    return row;
  }

  @override
  Future<int> transaction(
    String guest,
    int expectedRevision,
    String payload,
  ) async {
    if (row?.guest != guest || row?.revision != expectedRevision) {
      throw StorageFailure.conflict;
    }
    final next = (
      guest: guest,
      revision: expectedRevision + 1,
      payload: payload,
    );
    if (failure case final problem?) throw problem;
    row = next;
    return next.revision;
  }

  @override
  Future<void> delete(String? guest) async {
    if (guest != null && guest != row?.guest) throw StorageFailure.conflict;
    row = null;
  }

  @override
  Future<void> close() async {}
}

class CountingBackend implements BackendProbe {
  int calls = 0;

  @override
  Future<BackendState> check() async {
    calls++;
    return BackendState.available;
  }
}

void main() {
  testWidgets('empty sections, retry and Back keep the selected date', (
    t,
  ) async {
    final backend = CountingBackend();
    final db = MemoryDatabase();
    await db.open(create: true);
    var broken = false;
    final messenger = t.binding.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(AndroidDatabase.channel, (call) async {
      expect(call.method, 'kitchen');
      expect(call.arguments['guest'], db.row!.guest);
      final cmd = jsonDecode(call.arguments['request']);
      expect(cmd['row'], isNull);
      if (broken) throw PlatformException(code: 'io');
      return cmd['table'] == 'clock' ? '{"epoch":0,"profile":0}' : '[]';
    });
    addTearDown(() {
      messenger.setMockMethodCallHandler(AndroidDatabase.channel, null);
    });
    await t.pumpWidget(
      OfflineApp(repository: LocalRepository(db), backend: backend),
    );
    await t.pumpAndSettle();

    Future<void> tap(Finder target) async {
      await t.ensureVisible(target);
      await t.pumpAndSettle();
      await t.tap(target);
      await t.pumpAndSettle();
    }

    Future<void> visit(String label) async {
      await tap(find.byTooltip('Разделы'));
      await tap(find.text(label));
    }

    Future<void> back() async {
      await t.binding.handlePopRoute();
      await t.pumpAndSettle();
    }

    await visit('Каталог');
    expect(find.text('Встроенный каталог'), findsOneWidget);
    await tap(find.text('К личным рецептам'));
    expect(find.textContaining('Личных рецептов'), findsOneWidget);
    await tap(find.text('Холодильник'));
    expect(find.textContaining('Холодильник пуст'), findsOneWidget);
    expect(find.text('Добавить партию'), findsOneWidget);
    broken = true;
    await tap(find.byTooltip('Обновить'));
    expect(find.text('Добавить партию'), findsNothing);
    expect(find.textContaining('Холодильник пуст'), findsNothing);
    broken = false;
    await tap(find.text('Данные недоступны. Повторить'));
    await tap(find.byType(BackButton));
    expect(find.text('Создать рецепт'), findsOneWidget);
    await back();
    expect(find.text('Встроенный каталог'), findsOneWidget);
    await visit('Покупки');
    final tomorrow = shift(localDay(), 1);
    await tap(find.byTooltip('Следующий день'));
    await tap(find.text('Только текущий день'));
    await tap(find.text('Перейти к плану'));
    expect(find.text(tomorrow), findsOneWidget);
    await tap(find.text('Создать рецепт'));
    expect(find.text('Рецепт'), findsOneWidget);
    await back();
    expect(find.text(tomorrow), findsOneWidget);
    await back();
    expect(find.text('Дни готовки: $tomorrow'), findsOneWidget);
    expect(backend.calls, 0);
    await t.pumpWidget(const SizedBox());
  });

  testWidgets('Back during plan read restores the selected shopping days', (
    t,
  ) async {
    final backend = CountingBackend();
    final db = MemoryDatabase();
    await db.open(create: true);
    final gate = Completer<void>();
    var clocks = 0;
    var delayNext = false;
    final messenger = t.binding.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(AndroidDatabase.channel, (call) async {
      expect(call.method, 'kitchen');
      expect(call.arguments['guest'], db.row!.guest);
      final cmd = jsonDecode(call.arguments['request']);
      expect(cmd['row'], isNull);
      if (cmd['table'] != 'clock') return '[]';
      clocks++;
      if (delayNext) {
        delayNext = false;
        await gate.future;
      }
      return '{"epoch":0,"profile":0}';
    });
    addTearDown(() {
      if (!gate.isCompleted) gate.complete();
      messenger.setMockMethodCallHandler(AndroidDatabase.channel, null);
    });
    await t.pumpWidget(
      OfflineApp(repository: LocalRepository(db), backend: backend),
    );
    await t.pumpAndSettle();

    Future<void> tap(Finder target) async {
      await t.ensureVisible(target);
      await t.pumpAndSettle();
      await t.tap(target);
      await t.pumpAndSettle();
    }

    await tap(find.byTooltip('Разделы'));
    await tap(find.text('Покупки'));
    await tap(find.byTooltip('Следующая неделя'));
    await tap(find.text('Только текущий день'));
    final dates = t.widget<Schedule>(find.byType(Schedule)).dates!;
    final first = dates.day;
    final monday = shift(first, 1 - DateTime.parse(first).weekday);
    final others = [
      for (var i = 0; i < 7; i++)
        if (shift(monday, i) != first) shift(monday, i),
    ];
    await tap(find.byTooltip(others.first));
    await tap(find.byTooltip(others.last));
    await tap(find.byTooltip(others.last));
    final chosen = [first, others.first]..sort();
    expect(dates.selected, unorderedEquals(chosen));
    expect(dates.day, others.last);
    final before = clocks;
    delayNext = true;
    await tap(find.text('Перейти к плану'));
    expect(clocks, before + 1);
    expect(find.text('Обновляем план…'), findsOneWidget);
    expect(t.widget<Schedule>(find.byType(Schedule)).dates!.day, chosen.first);
    await t.binding.handlePopRoute();
    await t.pumpAndSettle();
    expect(t.widget<Schedule>(find.byType(Schedule)).shopping, isTrue);
    expect(find.text('Обновляем план…'), findsOneWidget);
    expect(clocks, before + 1);
    gate.complete();
    await t.pumpAndSettle();
    expect(clocks, before + 4);
    expect(find.text('Повторить чтение'), findsNothing);
    expect(find.text(others.last), findsOneWidget);
    expect(find.text('Дни готовки: ${chosen.join(", ")}'), findsOneWidget);
    expect(find.text('Перейти к плану'), findsOneWidget);
    expect(backend.calls, 0);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox());
  });

  test('unknown, none and zero remain distinct across a restart', () async {
    final db = MemoryDatabase();
    final repository = LocalRepository(db);
    expect(await repository.restore(), isNull);
    final guest = await repository.enter();
    expect(guest.profile, isNull);
    expect(guest.guest, matches(r'^[0-9a-f-]{36}$'));
    final profile = Profile(
      members: [Member(newLocalId(), 'А'), Member(newLocalId(), null)],
      preferences: {
        Preference.allergens: [],
        Preference.goals: ['Больше овощей'],
      },
      limits: {for (final limit in Limit.values) limit: 2},
      budget: Budget.parse('0,00', 'RUB'),
      useFridge: false,
      units: Units.metric,
      variety: Variety.varied,
    );
    final saved = await repository.save(guest, profile);
    expect(saved.revision, 1);
    await repository.close();
    final reopened = await LocalRepository(db).enter();
    expect(reopened.guest, guest.guest);
    expect(reopened.profile!.toJson(), profile.toJson());
    expect(reopened.profile!.preferences[Preference.exclusions], isNull);
    expect(reopened.profile!.preferences[Preference.allergens], isEmpty);
    expect(reopened.profile!.budget!.minor, 0);
    final edit = await repository.save(reopened, Profile(useFridge: true));
    expect(edit.revision, 2);
    expect((await repository.restore())!.profile!.useFridge, isTrue);
  });

  test('money is exact and invalid settings are rejected', () {
    expect(Budget.parse('123456789012.09', 'EUR').minor, 12345678901209);
    for (final value in ['-1', '1.999', 'NaN', '1e4', '']) {
      expect(() => Budget.parse(value, 'RUB'), throwsFormatException);
    }
    for (final l in Limit.values) {
      expect(() => Profile(limits: {l: 0}), throwsFormatException);
      expect(
        () => Profile(limits: {l: Profile.maximum(l) + 1}),
        throwsFormatException,
      );
    }
    expect(() => Profile(members: []), throwsFormatException);
    expect(
      () => Profile(members: const [Member('a', null), Member('a', null)]),
      throwsFormatException,
    );
  });

  test('stale, failed and foreign writes preserve data', () async {
    final db = MemoryDatabase();
    final repo = LocalRepository(db);
    final guest = await repo.enter();
    final saved = await repo.save(guest, Profile(units: Units.metric));
    final prior = db.row;
    final other = await LocalRepository(MemoryDatabase()).enter();
    for (final rejected in [guest, other]) {
      await expectLater(
        repo.save(rejected, Profile()),
        throwsA(StorageFailure.conflict),
      );
    }
    for (final error in [
      StorageFailure.io,
      StorageFailure.key,
      StorageFailure.schema,
    ]) {
      db.failure = error;
      await expectLater(repo.save(saved, Profile()), throwsA(error));
      await expectLater(repo.enter(), throwsA(error));
      expect(db.row, prior);
    }
    db.failure = null;
    await repo.reset(guest.guest, confirmed: false);
    expect(db.row, prior);
    await repo.reset(guest.guest, confirmed: true);
    expect(await repo.restore(), isNull);
    expect((await repo.enter()).guest, isNot(guest.guest));
    await expectLater(
      repo.reset(guest.guest, confirmed: true),
      throwsA(StorageFailure.conflict),
    );
  });

  testWidgets('sanitize native failures without fallback', (tester) async {
    final messenger = tester.binding.defaultBinaryMessenger;
    for (final error in StorageFailure.values) {
      messenger.setMockMethodCallHandler(AndroidDatabase.channel, (call) async {
        throw PlatformException(code: error.name, message: 'synthetic secret');
      });
      await expectLater(
        LocalRepository(AndroidDatabase()).enter(),
        throwsA(error),
      );
    }
    messenger.setMockMethodCallHandler(AndroidDatabase.channel, null);
  });

  testWidgets('guest profile, network opt-in and reset', (tester) async {
    final db = MemoryDatabase();
    final backend = CountingBackend();
    await tester.pumpWidget(
      OfflineApp(repository: LocalRepository(db), backend: backend),
    );
    await tester.pumpAndSettle();
    Future<void> tap(String label) async {
      final target = find.text(label);
      await tester.ensureVisible(target);
      await tester.pumpAndSettle();
      await tester.tap(target);
      await tester.pumpAndSettle();
    }

    await tap('Продолжить как гость');
    await tap('Создать профиль');
    await tester.enterText(find.byType(TextFormField).first, '2');
    await tester.pumpAndSettle();
    await tap('Сохранить');
    expect(find.text('Участники: 2'), findsOneWidget);
    expect(backend.calls, 0);
    await tap('Проверить подключение');
    expect(backend.calls, 1);
    expect(find.text('Сервер доступен'), findsOneWidget);
    await tap('Удалить локальные данные');
    await tap('Отмена');
    expect(db.row, isNotNull);
    await tap('Удалить локальные данные');
    await tap('Удалить навсегда');
    expect(db.row, isNull);
    expect(find.text('Продолжить как гость'), findsOneWidget);
  });

  testWidgets('large text, drawer and unavailable storage', (tester) async {
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final db = MemoryDatabase()..failure = StorageFailure.unavailable;
    await tester.pumpWidget(
      OfflineApp(
        repository: LocalRepository(db),
        backend: PublicApiProbe(null),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Ввод данных отключён'), findsOneWidget);
    expect(find.text('Создать профиль'), findsNothing);
    await tester.tap(find.text('Продолжить как гость'));
    await tester.pumpAndSettle();
    expect(find.text('Гость · только просмотр'), findsOneWidget);
    expect(db.row, isNull);
    await tester.tap(find.byTooltip('Разделы'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Рецепты'));
    await tester.pumpAndSettle();
    expect(find.textContaining('пока недоступен'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
