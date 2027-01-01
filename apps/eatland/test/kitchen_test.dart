import 'dart:convert';

import 'package:eatland/offline/catalog.dart';
import 'package:eatland/offline/kitchen.dart';
import 'package:eatland/offline/measures.dart';
import 'package:eatland/offline/profile.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';

const rice = {
  'id': 'rice',
  'name': 'Рис',
  'base': 'г',
  'basis': 100 * scale,
  'ккал': 300 * scale,
  'Белки': 0,
  'known': true,
};
RowData recipe(int grams) => {
  'portions': 2,
  'items': [
    for (final n in [grams - 1, 1])
      {'product': 'rice', 'facts': rice, 'amount': n * scale, 'unit': 'г'},
  ],
};
RowData lot(String id, int grams, String date) => {
  'id': id,
  'product': 'rice',
  'unit': 'г',
  'remaining': grams * scale,
  'expiry': date,
  'initial': grams * scale,
  'minor': grams * 10,
  'currency': 'RUB',
};
const day = '2026-12-21';

class Store {
  final tables = <String, List<RowData>>{};
  int epoch = 0;
  Future<String> call(String guest, String json) async {
    expect(guest, 'synthetic');
    final cmd = jsonDecode(json);
    if (cmd['table'] == 'clock') {
      return jsonEncode({'epoch': epoch, 'profile': 0});
    }
    final list = tables.putIfAbsent(cmd['table'], () => []);
    final RowData? row = cmd['row'];
    if (row == null)
      return jsonEncode(list.skip(cmd['offset']).take(64).toList());
    epoch++;
    row['rev']++;
    list.removeWhere((r) => r['id'] == row['id']);
    list.add(row);
    return jsonEncode(row);
  }
}

void main() {
  test('F7 failed second page hides all rows until a coherent retry', () async {
    var fail = false;
    var revision = 0;
    final offsets = <int>[];
    final db = KitchenRepository(
      'synthetic',
      send: (guest, request) async {
        final cmd = jsonDecode(request);
        expect(cmd['row'], isNull);
        if (cmd['table'] == 'clock') {
          return jsonEncode({
            'epoch': 1,
            'profile': revision,
            'last': {
              'token': 'one',
              'kind': 'buy',
              'base': 0,
              'state': 'applied',
            },
          });
        }
        if (cmd['table'] != 'lot') return '[]';
        final int offset = cmd['offset'];
        offsets.add(offset);
        if (fail && offset == 64) throw StateError('synthetic IO');
        return jsonEncode([
          for (var i = offset; i < offset + 64 && i < 65; i++)
            lot('lot-$i', 1, day),
        ]);
      },
    );
    await db.load(profileRevision: 0);
    expect(db.rows('lot'), hasLength(65));
    fail = true;
    await expectLater(db.load(profileRevision: 0), throwsStateError);
    expect(db.tables, isEmpty);
    expect(db.unavailable, isTrue);
    await expectLater(db.save('product', {}), throwsFormatException);
    fail = false;
    revision++;
    await expectLater(
      db.load(profileRevision: 0),
      throwsA(isA<StaleProfile>()),
    );
    expect(db.tables, isEmpty);
    await db.load(profileRevision: 1);
    expect(db.rows('lot').last['id'], 'lot-64');
    expect(db.notice, contains('Покупка подтверждена'));
    expect(offsets, [0, 64, 0, 64, 0, 64]);
  });

  testWidgets('stale profile is not an empty fridge', (t) async {
    var restored = false;
    final db = KitchenRepository('synthetic', send: Store().call);
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: Catalog(
            db,
            null,
            'lot',
            revision: 1,
            restore: () => restored = true,
          ),
        ),
      ),
    );
    await t.pumpAndSettle();
    expect(find.textContaining('Профиль изменён'), findsOneWidget);
    expect(find.text('Добавить партию'), findsNothing);
    await t.tap(find.text('Данные недоступны. Повторить'));
    expect(restored, isTrue);
    await t.pumpWidget(const SizedBox());
  });

  test('F1 current and edition restrictions are cumulative', () {
    final profile = Profile(
      preferences: {
        Preference.allergens: [' орех '],
        Preference.exclusions: ['Крупа'],
      },
    );
    final original = cloneRow(recipe(100));
    final snapshot = jsonEncode(original);
    Estimate check(RowData current) => calculate(
      original,
      [lot('a', 100, day)],
      2,
      day,
      profile,
      current: {'rice': current},
    );
    for (final change in [
      {'allergens': 'Соя, ОРЕХ'},
      {'name': 'КРУПА'},
      {'deleted': true},
      {'known': false},
    ]) {
      final result = check({...rice, ...change});
      expect(result.blocked, isTrue);
      expect(result.status, isNot('Всё есть'));
      expect(result.warnings, isNotEmpty);
    }
    expect(jsonEncode(original), snapshot);
    original['items'].first['facts']['allergens'] = 'Орех';
    expect(check(rice).blocked, isTrue);
  });

  testWidgets('F1 catalog filter and details use current facts', (t) async {
    final store = Store();
    store.tables['product'] = [
      {...rice, 'allergens': 'ОРЕХ'},
    ];
    store.tables['recipe'] = [
      {
        ...recipe(100),
        'id': 'r',
        'normalized': 'каша',
        'name': 'Каша',
        'steps': ['Сварить'],
      },
    ];
    store.tables['lot'] = [lot('a', 100, '2099-12-31')];
    final profile = Profile(
      preferences: {
        Preference.allergens: ['Орех'],
      },
    );
    final db = KitchenRepository('synthetic', send: store.call);
    await t.pumpWidget(
      MaterialApp(home: Scaffold(body: Catalog(db, profile, 'recipe'))),
    );
    await t.pumpAndSettle();
    expect(find.textContaining('Ограничения профиля'), findsOneWidget);
    await t.tap(find.text('Каша'));
    await t.pumpAndSettle();
    expect(find.text('Рис · ограничение профиля'), findsOneWidget);
    await t.pageBack();
    await t.pumpAndSettle();
    await t.tap(find.text('Всё есть'));
    await t.pumpAndSettle();
    expect(find.text('Каша'), findsNothing);
    expect(find.textContaining('Ничего не найдено'), findsOneWidget);
    await t.tap(find.text('Сбросить поиск и фильтры'));
    await t.pumpAndSettle();
    expect(find.text('Каша'), findsOneWidget);
    expect(find.textContaining('Ограничения профиля'), findsOneWidget);
    await t.pumpWidget(const SizedBox());
  });

  test('Russian search, decimal limits, dimensions and reversibility', () {
    expect(norm('  Ёж   РИС '), 'еж рис');
    expect(raw('0,001'), 1000);
    expect(raw('0.001'), 1000);
    for (final invalid in ['', '-1', '1e3', '1.0000001', '1000000000', '0']) {
      expect(() => raw(invalid), throwsFormatException);
    }
    expect(() => raw('1.1', unit: 'шт'), throwsFormatException);
    expect(() => Q(1) / Q(0), throwsFormatException);
    expect(convert(Q(1), 'г', 'мл', {}), isNull);
    expect(convert(Q(1), 'шт', 'кг', {}), isNull);
    expect(convert(Q(1), 'кг', 'мг', {})!.show(), '1000000');
    expect(convert(Q(1), 'л', 'мл', {})!.show(), '1000');
    final facts = {'density': raw('0,8'), 'piece': raw('42')};
    for (final a in units) {
      for (final b in units) {
        final q = convert(Q(9, 7), a, b, facts)!;
        expect(convert(q, b, a, facts)!.compareTo(Q(9, 7)), 0);
      }
    }
    expect(Q(1, 8).show(2), '0,13');
  });
  test('FEFO, partial nutrition, unknown expiry and duplicate ingredients', () {
    final stocks = [
      lot('expired', 100, '2026-12-20'),
      lot('last', 200, '2026-12-29'),
      lot('first', 150, day),
    ];
    stocks[1]['minor'] = 4000;
    Estimate run(int count) => calculate(recipe(180), stocks, count, day, null);
    final e = run(2);
    expect(e.status, 'Всё есть');
    expect(e.costs['RUB']!.show(), '2100');
    expect(e.needs.single.excluded, 1);
    expect(e.totals['ккал']!.show(), '540');
    expect(e.missing['Белки'], isEmpty);
    expect(e.missing['Жиры'], {'Рис'});
    stocks[1]['remaining'] = 20 * scale;
    expect(run(2).needs.single.deficit.show(), '10');
    expect(run(1).totals['ккал']!.show(), '270');
    expect(run(2).needs.single.required.show(), '180');
    stocks[1]['expiry'] = '';
    expect(run(2).incomplete, isTrue);
    expect(calculate(recipe(180), [], 2, day, null).shortCount, 1);
    expect(
      calculate(
        recipe(180),
        stocks,
        2,
        day,
        Profile(
          preferences: {
            Preference.exclusions: ['рис'],
          },
        ),
      ).blocked,
      isTrue,
    );
  });
  test('calendar, boundaries and journal', () {
    final l = lot('a', 1, day);
    expect(freshness(l, '2026-12-20', 1), 'Скоро истекает');
    expect(freshness(l, day, 3), 'Сегодня');
    expect(freshness(l, '2026-12-22', 3), 'Истёк');
    expect(() => calendar('2026-02-29'), throwsFormatException);
    expect(() => movement(l, 'Порча', 2 * scale), throwsFormatException);
    final empty = movement(l, 'Расход', scale);
    expect(freshness(empty, day, 3), 'Запас закончился');
    expect(empty['event']['delta'], -scale);
    expect(movement(empty, 'Пополнение', scale)['remaining'], scale);
    expect(movement(l, 'Корректировка', 0)['remaining'], 0);
  });
  for (final premium in [false, true]) {
    test('Capacity and downgrade $premium', () async {
      final store = Store();
      final db = KitchenRepository(
        'synthetic',
        send: store.call,
        verifiedPremium: premium,
      );
      final limit = premium ? 200 : 10;
      for (int i = 0; i < limit; i++) {
        await db.save('lot', {...fresh(), 'product': '$i', 'remaining': 1});
      }
      expect(db.positions.length, limit);
      await db.save('lot', {...fresh(), 'product': '0', 'remaining': 1});
      await expectLater(
        db.save('lot', {...fresh(), 'product': 'new', 'remaining': 1}),
        throwsFormatException,
      );
      final reopened = KitchenRepository('synthetic', send: store.call);
      await reopened.load();
      expect(reopened.positions.length, limit);
      await reopened.save('lot', {
        ...reopened.rows('lot').first,
        'remaining': 0,
      });
      await expectLater(
        reopened.save('lot', {...fresh(), 'product': 'new', 'remaining': 1}),
        throwsFormatException,
      );
    });
  }
  testWidgets('guest creates product, recipe, lot, stars and reopens offline', (
    t,
  ) async {
    final store = Store();
    Future<void> start(String section) async {
      await t.pumpWidget(
        MaterialApp(
          key: UniqueKey(),
          home: Scaffold(
            body: Catalog(
              KitchenRepository('synthetic', send: store.call),
              null,
              section,
            ),
          ),
        ),
      );
      await t.pumpAndSettle();
    }

    Future<void> tap(String s) async {
      final f = find.text(s).last;
      await t.ensureVisible(f);
      await t.pumpAndSettle();
      await t.tap(f);
      await t.pumpAndSettle();
    }

    Future<void> type(String key, String value) async {
      final f = find.byKey(ValueKey(key));
      await t.ensureVisible(f);
      await t.enterText(f, value);
      await t.pumpAndSettle();
    }

    await start('recipe');
    await tap('Создать рецепт');
    await type('name', 'Каша');
    await tap('Добавить ингредиент');
    await tap('Выбрать продукт *');
    await tap('Создать продукт');
    await type('name', 'Рис');
    await tap('Сохранить');
    await type('amount', '90');
    await tap('Сохранить');
    await t.enterText(find.widgetWithText(TextFormField, 'Шаг 1'), 'Сварить');
    await tap('Сохранить');
    await tap('В избранное');
    expect(find.text('Не хватает: 1'), findsOneWidget);
    await start('lot');
    await tap('Добавить партию');
    await tap('Выбрать продукт *');
    await tap('Рис');
    await type('amount', '100');
    await type('expiry', '2099-12-31');
    await type('price', '24,50');
    await tap('Сохранить');
    expect(store.tables['lot']!.single['minor'], 2450);
    await start('recipe');
    await tap('Избранное');
    await tap('Каша');
    expect(find.text('Всё есть'), findsOneWidget);
    await t.tap(find.byTooltip('Больше порций'));
    await t.pumpAndSettle();
    expect(find.text('Не хватает: 1'), findsOneWidget);
    expect(store.tables['lot']!.single['remaining'], 100 * scale);
    await t.pumpWidget(const SizedBox());
  });

  test('Unknown conversion, optional shortages, no price vs zero and confirmed allergens', () {
    final r = recipe(100);
    final l = lot('a', 100, day)..['unit'] = 'мл';
    expect(calculate(r, [l], 2, day, null).incomplete, isTrue);
    l['unit'] = 'г';
    l['minor'] = null;
    final unknown = calculate(r, [l], 2, day, null);
    expect(unknown.price(Q(1)), contains('неизвестна'));
    l['minor'] = 0;
    final free = calculate(r, [l], 2, day, null);
    expect(free.price(Q(1)), contains('0 RUB'));
    expect(free.known.contains('Жиры'), isFalse);
    expect(free.known.contains('Белки'), isTrue);
    final allergens = Profile(
      preferences: {
        Preference.allergens: ['Молоко'],
      },
    );
    r['items'].first['facts'] = {...rice, 'allergens': 'молоко'};
    expect(calculate(r, [l], 2, day, allergens).blocked, isTrue);
    r['items'].last['optional'] = true;
    l['remaining'] = 99 * scale;
    final subset = calculate(r, [l], 2, day, null);
    expect(subset.status, 'Всё есть');
    expect(subset.needs.last.deficit.show(), '1');
  });
  test('Ingredient snapshots independent of product mutation and copies', () {
    final original = cloneRow(recipe(125));
    final copy = cloneRow(original);
    copy['items'].first['facts']['name'] = 'Крупа';
    expect(original['items'].first['facts']['name'], 'Рис');
    for (int n = 1; n < 101; n++) {
      final estimate = calculate(original, [], n, day, null);
      expect((estimate.totals['ккал']! * Q(2, n)).show(), '375');
      expect((estimate.totals['ккал']! * Q(2, n) * Q(100, 250)).show(), '150');
    }
  });
  testWidgets(
    'Narrow screen, large font, error retry, validation and discarded changes',
    (t) async {
      t.view.physicalSize = const Size(340, 690);
      t.view.devicePixelRatio = 1;
      t.platformDispatcher.textScaleFactorTestValue = 1.6;
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      addTearDown(t.platformDispatcher.clearTextScaleFactorTestValue);
      final store = Store();
      bool error = true;
      final db = KitchenRepository(
        'synthetic',
        send: (g, s) async {
          if (error) throw StateError('unavailable');
          return store.call(g, s);
        },
      );
      await t.pumpWidget(
        MaterialApp(home: Scaffold(body: Catalog(db, null, 'product'))),
      );
      await t.pumpAndSettle();
      error = false;
      await t.tap(find.text('Данные недоступны. Повторить'));
      await t.pumpAndSettle();
      await t.tap(find.text('Создать продукт'));
      await t.pumpAndSettle();
      await t.tap(find.text('Сохранить'));
      await t.pumpAndSettle();
      expect(find.text('Укажите название'), findsOneWidget);
      await t.enterText(
        find.byKey(const ValueKey('name')),
        'Длинное русское название продукта для всей семьи',
      );
      await t.pumpAndSettle();
      await t.binding.handlePopRoute();
      await t.pumpAndSettle();
      await t.tap(find.text('Выйти'));
      await t.pumpAndSettle();
      expect(db.rows('product'), isEmpty);
      expect(t.takeException(), isNull);
      await t.pumpWidget(const SizedBox());
    },
  );

  testWidgets(
    'Product duplicate choice, archive, recovery and confirmed removal',
    (t) async {
      final store = Store();
      final db = KitchenRepository('synthetic', send: store.call);
      await t.pumpWidget(
        MaterialApp(home: Scaffold(body: Catalog(db, null, 'product'))),
      );
      await t.pumpAndSettle();
      Future<void> tap(String text) async {
        final found = find.text(text).last;
        await t.ensureVisible(found);
        await t.pumpAndSettle();
        await t.tap(found);
        await t.pumpAndSettle();
      }

      Future<void> add(String name) async {
        await tap('Создать продукт');
        await t.enterText(find.byKey(const ValueKey('name')), name);
        await tap('Сохранить');
      }

      await add('Мёд');
      await t.pageBack();
      await t.pumpAndSettle();
      await add('МЕД');
      await tap('Выбрать существующий');
      expect(db.rows('product'), hasLength(1));
      await tap('Редактировать');
      await t.enterText(find.byKey(const ValueKey('name')), 'Мёд цветочный');
      await tap('Сохранить');
      await tap('В архив');
      expect(db.rows('product').single['archived'], isTrue);
      await tap('Фильтры и сортировка');
      await tap('Все');
      await tap('Архив');
      await tap('Мёд цветочный');
      await tap('Восстановить');
      expect(db.rows('product').single['archived'], isFalse);
      await tap('Архив');
      await tap('Все');
      await tap('Мёд цветочный');
      await tap('Удалить');
      await tap('Отмена');
      expect(db.rows('product').single['deleted'], isNull);
      await tap('Удалить');
      await tap('Удалить');
      expect(db.rows('product').single['deleted'], isTrue);
      await t.pumpWidget(const SizedBox());
    },
  );
}
