import 'package:eatland/offline/channel.dart';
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
