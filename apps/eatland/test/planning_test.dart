import 'dart:convert';

import 'package:eatland/offline/catalog.dart';
import 'package:eatland/offline/kitchen.dart';
import 'package:eatland/offline/measures.dart';
import 'package:eatland/offline/planning.dart';
import 'package:eatland/offline/schedule.dart';
import 'package:eatland/offline/profile.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'kitchen_test.dart' show recipe, lot, day, rice;

RowData meal(String id, String date) => {
  'id': id,
  'version': '12345678',
  'rev': 1,
  'slot': 'Обед',
  'day': date,
  'portions': 2,
  'status': 'plan',
  'recipe': {
    ...recipe(100),
    'name': 'Рис',
    'version': '12345678',
    'steps': ['Сварить'],
  },
};
void main() {
  for (final width in [320.0, 360.0]) {
    testWidgets('empty shopping at 200% on $width', (t) async {
      t.view.devicePixelRatio = 1;
      t.view.physicalSize = Size(width, 720);
      t.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      addTearDown(t.platformDispatcher.clearTextScaleFactorTestValue);
      final db = KitchenRepository(
        'synthetic',
        send: (_, request) async => jsonDecode(request)['table'] == 'clock'
            ? '{"epoch":0,"profile":0}'
            : '[]',
      );
      String? target;
      final dates = ScheduleDates('2028-02-29');
      await t.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: Schedule(
              db,
              null,
              0,
              true,
              dates: dates,
              openPlan: (day) => target = day,
            ),
          ),
        ),
      );
      await t.pumpAndSettle();
      final button = find.text('Перейти к плану');
      await t.scrollUntilVisible(button, 200);
      await t.pumpAndSettle();
      await t.tap(button);
      expect(target, '2028-02-29');
      expect(t.takeException(), isNull);
      await t.pumpWidget(const SizedBox());
    });
  }

  final profileWithNut = Profile(
    preferences: {
      Preference.allergens: ['Орех'],
    },
  );
  List<RowData> shared(String date) {
    final unsafe = meal('a', date);
    final items = List<RowData>.from(unsafe['recipe']['items']);
    items.add({
      'product': 'nut',
      'unit': 'г',
      'amount': 10 * scale,
      'facts': {
        'id': 'nut',
        'name': 'Фундук',
        'known': true,
        'base': 'г',
        'allergens': 'ОРЕХ',
      },
    });
    unsafe['recipe']['items'] = items;
    return [unsafe, meal('b', date)];
  }

  test('F1 optional risk warns without taking or blocking the safe dish', () {
    final m = cloneRow(meal('a', day));
    m['recipe']['items'].add({
      'product': 'nut',
      'optional': true,
      'unit': 'г',
      'amount': scale,
      'facts': {...rice, 'id': 'nut', 'name': 'Добавка'},
    });
    final before = jsonEncode(m);
    final menu = Menu(
      [m],
      [lot('a', 100, day), lot('b', 1, day)..['product'] = 'nut'],
      day,
      profileWithNut,
      products: [
        rice,
        {...rice, 'id': 'nut', 'name': 'Добавка', 'allergens': 'ОРЕХ'},
      ],
    );
    final dish = menu.dishes.single;
    expect(dish.ready, isTrue);
    expect(dish.takes.single['id'], 'a');
    expect(menu.shopping.single.id, 'rice');
    expect(dish.estimate.optionalRisk, isTrue);
    expect(
      menu.totals.warnings,
      contains('Добавка (по желанию) · ограничение профиля'),
    );
    expect(jsonEncode(m), before);
  });

  RowData fraction(String id, String date, String unit, int amount, int base) {
    final m = cloneRow(meal(id, date));
    m['portions'] = 1;
    m['recipe']['portions'] = base;
    m['recipe']['items'] = [
      {'product': 'rice', 'facts': rice, 'amount': amount, 'unit': unit},
    ];
    return m;
  }

  test('F5 two halves need two pieces, partial purchase counted once', () {
    final next = shift(day, 1);
    final meals = [
      fraction('b', next, 'шт', scale, 2),
      fraction('a', day, 'шт', scale, 2),
    ];
    final stock = <RowData>[];
    Menu menu() => Menu(meals, stock, day, null);
    final need = menu().shopping.single;
    expect(need.deficit.show(), '1');
    expect(need.purchase.show(), '2');
    expect(need.conservative, isFalse);
    expect(need.required.show(), '1');
    stock.add(lot('early', 1, day)..['unit'] = 'шт');
    expect(menu().shopping.single.deficit.show(), '0,5');
    expect(menu().shopping.single.purchase.show(), '1');
    stock.add(lot('late', 1, next)..['unit'] = 'шт');
    final covered = menu();
    expect(covered.shopping.single.purchase.positive, isFalse);
    expect(covered.dishes.first.takes.single['id'], 'early');
    expect(covered.dishes.last.takes.single['id'], 'late');
    expect(covered.dishes.every((d) => d.ready), isTrue);
    stock.last['expiry'] = day;
    expect(menu().shopping.single.purchase.show(), '1');
  });

  for (final mlFirst in [true, false]) {
    test('F5 shared FEFO across historical versions, mlFirst=$mlFirst', () {
      RowData version(String id, String unit, {bool density = false}) {
        final m = fraction(id, day, unit, scale, 1);
        m['version'] = m['recipe']['version'] = 'edition-$id';
        m['recipe']['items'].first['facts'] = {
          ...rice,
          if (density) 'density': scale,
        };
        return m;
      }

      final rows = [
        version('A', 'г'),
        version('B', 'мл'),
        version('C', 'г', density: true),
        version('D', 'мл'),
      ];
      final menu = Menu(rows, [], day, null);
      final grams = menu.shopping.first;
      final ml = menu.shopping.last;
      expect(grams.unit, 'г');
      expect(ml.unit, 'мл');
      expect(grams.deficit.show(), '2');
      expect(ml.deficit.show(), '2');
      expect(grams.conservative && ml.conservative, isTrue);
      expect(grams.purchase.show(), '2');
      expect(ml.purchase.show(), '3');

      Menu replay(Q mass, Q volume) => Menu(
        rows,
        [
          lot(mlFirst ? 'b' : 'a', int.parse(mass.show()), day),
          lot(mlFirst ? 'a' : 'b', int.parse(volume.show()), day)
            ..['unit'] = 'мл',
        ],
        day,
        null,
      );
      final old = replay(Q(2), Q(2));
      expect(old.dishes.last.ready, !mlFirst);
      expect(old.dishes[2].takes.single['id'], 'a');
      final covered = replay(grams.purchase, ml.purchase);
      expect(covered.dishes.every((d) => d.ready), isTrue);
      expect(covered.shopping.every((n) => !n.deficit.positive), isTrue);
      expect(covered.dishes.last.takes.single['id'], mlFirst ? 'a' : 'b');
    });
  }

  test('F5 thirds of a micro-unit, incompatible groups and exclusions', () {
    final rows = [
      for (final id in ['a', 'b', 'c']) fraction(id, day, 'г', 1, 3),
      fraction('d', day, 'мл', 1, 3),
      shared(day).first..['id'] = 'z',
    ];
    final menu = Menu(rows, [], day, profileWithNut);
    expect(menu.shopping, hasLength(2));
    expect(menu.shopping.first.deficit.compareTo(Q(1, scale)), 0);
    expect(menu.shopping.first.purchase.compareTo(Q(3, scale)), 0);
    expect(menu.shopping.last.purchase.compareTo(Q(1, scale)), 0);
    expect(menu.restricted, isNotEmpty);
    expect(menu.restricted.every((n) => !n.purchase.positive), isTrue);
    final supplied = Menu(
      rows,
      [lot('micro', 1, day)..['remaining'] = 3],
      day,
      profileWithNut,
    );
    expect(supplied.shopping.first.deficit.positive, isFalse);
    expect(supplied.shopping.last.purchase.compareTo(Q(1, scale)), 0);
  });

  test('R02 blocked first dish neither reserves rice nor exposes nuts', () {
    final lots = [lot('late', 40, '2099-12-31'), lot('early', 10, day)];
    Menu menu() => Menu(shared(day), lots, day, profileWithNut);
    final m = menu();
    expect(m.restricted.map((n) => n.id), ['rice', 'nut']);
    expect(m.restricted.first.required.show(), '100');
    expect(m.dishes.first.takes, isEmpty);
    expect(m.dishes.first.ready, isFalse);
    expect(m.dishes.last.takes.map((t) => t['id']), ['early', 'late']);
    expect(m.shopping.single.id, 'rice');
    expect(m.shopping.single.deficit.show(), '50');
    lots.add(lot('partial', 20, '2098-01-01'));
    final partial = menu();
    expect(partial.shopping.single.deficit.show(), '30');
    expect(partial.shopping.single.id, 'rice');
    expect(partial.restricted.map((n) => (n.id, n.required.show(), n.unit)), [
      ('rice', '100', 'г'),
      ('nut', '10', 'г'),
    ]);
    expect(partial.restricted.every((n) => !n.purchase.positive), isTrue);
    expect(partial.dishes.last.takes.map((t) => t['id']), [
      'early',
      'partial',
      'late',
    ]);
    lots.add(lot('topup', 30, '2099-12-31'));
    final full = menu();
    expect(full.dishes.last.ready, isTrue);
    expect(full.dishes.first.ready, isFalse);
    expect(full.shopping.single.deficit.positive, isFalse);
    expect(full.restricted.last.id, 'nut');
  });
  test('R01 same raw draws as native for thirds, kg, density and FEFO', () {
    final a = meal('a', day)..['portions'] = 1;
    a['recipe']['portions'] = 3;
    a['recipe']['items'] = [
      ...a['recipe']['items'],
      {
        'product': 'oil',
        'unit': 'г',
        'amount': 100 * scale,
        'facts': {
          'id': 'oil',
          'name': 'Масло',
          'base': 'г',
          'density': 800000,
          'known': true,
        },
      },
      {
        'product': 'nut',
        'unit': 'г',
        'optional': true,
        'amount': 3 * scale,
        'facts': {
          'id': 'nut',
          'name': 'Орех',
          'base': 'г',
          'known': true,
          'allergens': 'орех',
        },
      },
    ];
    final menu = Menu(
      [a],
      [
        lot('early', 10, day),
        lot('late', 1, '2099-12-31')..['unit'] = 'кг',
        lot('wrong', 100, day)..['unit'] = 'мл',
        lot('expired', 100, '2000-01-01'),
        lot('oil', 100, day)..addAll({'unit': 'мл', 'product': 'oil'}),
      ],
      day,
      profileWithNut,
    );
    expect(menu.dishes.single.ready, isTrue);
    expect(menu.dishes.single.takes.map((t) => t['amount']), [
      10000000,
      23334,
      41666667,
    ]);
    expect(menu.shopping.map((n) => n.id), ['rice', 'oil']);
  });
  testWidgets(
    'R02 safe purchase survives shared restricted ingredient and partial refill',
    (t) async {
      final date = localDay();
      final lots = [lot('12345678', 50, '2099-12-31')];
      int writes = 0;
      final db = KitchenRepository(
        'guest',
        send: (g, r) async {
          final cmd = jsonDecode(r);
          if (cmd['table'] == 'clock')
            return jsonEncode({'epoch': writes, 'profile': 0});
          final RowData? row = cmd['row'];
          if (row != null) {
            expect(cmd['purchase'], true);
            expect(row['product'], 'rice');
            expect(row['remaining'], 20 * scale);
            writes++;
            lots.add(row);
            return jsonEncode(row);
          }
          return jsonEncode(switch (cmd['table']) {
            'meal' => shared(date),
            'lot' => lots,
            _ => [],
          });
        },
      );
      await t.pumpWidget(
        MaterialApp(
          home: Scaffold(body: Schedule(db, profileWithNut, 0, true)),
        ),
      );
      await t.pumpAndSettle();
      Future<void> tap(String label) async {
        final f = find.text(label);
        await t.ensureVisible(f);
        await t.pumpAndSettle();
        await t.tap(f);
        await t.pumpAndSettle();
      }

      // ListView may not have built the next row yet. Visit in display order.
      Future<void> reveal(Finder target) async {
        await t.scrollUntilVisible(target, 120);
        await t.pumpAndSettle();
        expect(target, findsOneWidget);
        expect(target.hitTestable(), findsOneWidget);
      }

      Future<void> safeOffer(int grams) async {
        final summary = find.textContaining('не хватает $grams г');
        await reveal(summary);
        expect(t.widget<Text>(summary).data, startsWith('Рис · нужно 100 г'));
        final button = find.text('Внести покупку');
        await reveal(button);
        expect(
          find.descendant(
            of: find.ancestor(of: summary, matching: find.byType(Card)),
            matching: button,
          ),
          findsOneWidget,
        );
      }

      await reveal(find.textContaining('Фундук · ограничение профиля'));
      await safeOffer(50);
      await tap('Внести покупку');
      await t.enterText(find.byType(TextFormField).first, '20');
      await t.enterText(find.byType(TextFormField).at(1), '2099-12-31');
      await tap('Проверить покупку');
      await tap('Подтвердить покупку');
      expect(writes, 1);
      await safeOffer(30);
      await reveal(find.textContaining('Рис · исключено 100 г'));
      await reveal(find.textContaining('Фундук · исключено 10 г'));
      expect(writes, 1);
      expect(lots.map((row) => row['product']), ['rice', 'rice']);
    },
  );

  testWidgets(
    'R02 restricted dish alone offers no purchase anywhere in the list',
    (t) async {
      // Fit the entire list so findsNothing cannot miss an off-screen button.
      t.view.devicePixelRatio = 1;
      t.view.physicalSize = const Size(800, 2000);
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      final date = localDay();
      final db = KitchenRepository(
        'guest',
        send: (_, request) async {
          final cmd = jsonDecode(request);
          expect(cmd['row'], isNull);
          return jsonEncode(switch (cmd['table']) {
            'clock' => {'epoch': 0, 'profile': 0},
            'meal' => [shared(date).first],
            _ => [],
          });
        },
      );
      await t.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: Schedule(
              db,
              profileWithNut,
              0,
              true,
              dates: ScheduleDates(date),
            ),
          ),
        ),
      );
      await t.pumpAndSettle();
      final list = t.state<ScrollableState>(find.byType(Scrollable));
      expect(list.position.maxScrollExtent, 0);
      expect(find.text('Рис · исключено 100 г').hitTestable(), findsOneWidget);
      expect(
        find.text('Фундук · исключено 10 г').hitTestable(),
        findsOneWidget,
      );
      expect(find.text('Внести покупку'), findsNothing);
      expect(find.byType(FilledButton), findsNothing);
      await t.pumpWidget(const SizedBox());
    },
  );
  test('Newly recorded allergen blocks an old edition', () {
    final profile = Profile(
      preferences: {
        Preference.allergens: ['Орех'],
      },
    );
    final m = Menu(
      [meal('a', day)],
      [lot('x', 100, day)],
      day,
      profile,
      products: [
        {
          'id': 'rice',
          'name': 'Рис',
          'known': true,
          'base': 'г',
          'rev': 2,
          'allergens': 'орех',
        },
      ],
    );
    expect(m.restricted.single.id, 'rice');
    expect(m.shopping, isEmpty);
    expect(m.dishes.single.ready, isFalse);
  });
  test('Partial purchases cover the exact shortage once', () {
    final lots = [lot('a', 30, day)];
    Menu menu() => Menu([meal('a', day)], lots, day, null);
    expect(menu().shopping.single.deficit.show(), '70');
    lots.add(lot('b', 40, day));
    expect(menu().shopping.single.deficit.show(), '30');
    lots.add(lot('c', 30, day));
    expect(menu().shopping.single.deficit.positive, isFalse);
    expect(menu().dishes.single.ready, isTrue);
  });
  test('Civil dates and shared FEFO across days and dishes', () {
    expect(shift('2027-01-01', -1), '2026-12-31');
    expect(shift('2024-02-28', 1), '2024-02-29');
    expect(shift('2024-02-29', 1), '2024-03-01');
    final next = shift(day, 1);
    final m = Menu(
      [meal('b', next), meal('a', day), meal('c', next)],
      [
        lot('late', 120, next),
        lot('early', 150, day),
        lot('old', 200, shift(day, -1)),
      ],
      day,
      null,
    );
    expect(m.dishes.first.takes.single['id'], 'early');
    expect(m.dishes.last.takes.single['amount'], 20 * scale);
    expect(m.shopping.single.deficit.show(), '80');
    expect(m.totals.known, contains('Белки'));
    expect(m.totals.totals['Белки']!.show(), '0');
    expect(m.totals.known, isNot(contains('Жиры')));
    expect(m.totals.partialPrice, isTrue);
    expect(m.totals.costs['RUB']!.show(), '2200');
  });
  test('Exact mass, incompatible units and cooked receipt', () {
    final a = meal('a', day);
    for (final item in a['recipe']['items']) {
      item['unit'] = 'мг';
    }
    final b = meal('b', day);
    final m = Menu([a, b], [lot('x', 100, day)], day, null);
    expect(m.shopping.single.deficit.show(), '100');
    for (final item in a['recipe']['items']) {
      item['unit'] = 'мл';
    }
    expect(Menu([a, b], [], day, null).shopping.last.uncertain, isTrue);
    b.addAll({
      'status': 'cook',
      'receipt': [lot('x', 100, day)],
    });
    final cooked = Menu([b], [], shift(day, 1), null);
    expect(cooked.shopping, isEmpty);
    expect(cooked.totals.costs['RUB']!.show(), '1000');
    expect(withdrawal(Q(1, 3), 'шт'), scale);
  });
  testWidgets('F7 saved cook then failed load hides stale stock on reopen', (
    t,
  ) async {
    final date = localDay();
    final stock = lot('12345678', 30, date)
      ..addAll({'location': 'Дом', 'rev': 1});
    final m = fraction('a', date, 'г', 20 * scale, 1);
    var writes = 0;
    var fail = false;
    final db = KitchenRepository(
      'guest',
      send: (g, r) async {
        final cmd = jsonDecode(r);
        if (cmd['table'] == 'clock') {
          return jsonEncode({'epoch': writes, 'profile': 0});
        }
        if (cmd['row'] != null) {
          writes++;
          stock['remaining'] = 10 * scale;
          stock['rev'] = 2;
          m.addAll({
            'status': 'cook',
            'rev': 2,
            'receipt': [lot('12345678', 20, date)],
          });
          fail = true;
          return jsonEncode(m);
        }
        if (fail && cmd['table'] == 'recipe') throw StateError('read');
        return jsonEncode(switch (cmd['table']) {
          'meal' => [m],
          'lot' => [stock],
          'product' => [rice],
          _ => [],
        });
      },
    );
    final epoch = await db.load(profileRevision: 0);
    final menu = Menu(db.rows('meal'), db.rows('lot'), date, null);
    final dish = menu.dishes.single;
    await db.save(
      'meal',
      {...m, 'takes': dish.takes},
      epoch: epoch,
      today: date,
      action: 'cook',
    );
    expect(db.tables, isEmpty);
    await expectLater(db.load(), throwsStateError);
    expect(db.tables, isEmpty);
    await expectLater(db.save('meal', m), throwsFormatException);
    await t.pumpWidget(
      MaterialApp(home: Scaffold(body: Catalog(db, null, 'lot'))),
    );
    await t.pumpAndSettle();
    expect(find.textContaining('30 г'), findsNothing);
    expect(find.text('Добавить партию'), findsNothing);
    expect(find.textContaining('Запись сохранена'), findsOneWidget);
    fail = false;
    await t.tap(find.textContaining('Повторить чтение'));
    await t.pumpAndSettle();
    expect(find.textContaining('10 г'), findsOneWidget);
    expect(find.textContaining('Запись сохранена'), findsOneWidget);
    expect(db.notice, contains('Данные сверены'));
    await expectLater(
      db.save('meal', m, epoch: epoch, today: date, action: 'cook'),
      throwsFormatException,
    );
    await t.pumpWidget(
      MaterialApp(home: Scaffold(body: Schedule(db, null, 0, false))),
    );
    await t.pumpAndSettle();
    expect(find.textContaining('не повторяйте операцию'), findsOneWidget);
    expect(find.text('Приготовлено'), findsOneWidget);
    expect(find.text('Готовить'), findsNothing);
    expect(writes, 1);
    await t.pumpWidget(const SizedBox());
  });

  for (final buy in [true, false]) {
    test('F7 lost response, read-only reconciliation buy=$buy', () async {
      final original = meal('m', day);
      final source = lot('stock', 100, day)..['rev'] = 1;
      final purchase = movement(
        {...fresh(), 'product': 'rice', 'unit': 'г'},
        'Добавление',
        scale,
      );
      final request = buy
          ? purchase
          : {
              ...original,
              'takes': [
                {'id': 'stock', 'rev': 1, 'amount': 100 * scale},
              ],
            };
      var writes = 0, profile = 0;
      var mismatch = true;
      String? sent;
      final db = KitchenRepository(
        'guest',
        send: (g, r) async {
          expect(g, 'guest');
          final cmd = jsonDecode(r);
          if (cmd['table'] == 'clock') {
            return jsonEncode({'epoch': writes, 'profile': profile});
          }
          if (cmd['table'] == 'receipt') {
            expect(cmd['scope'], g);
            expect(cmd['body'], sent);
            expect(cmd['token'], jsonDecode(sent!)['token']);
            return jsonEncode({
              'state': 'applied',
              'token': cmd['token'],
              'base': 0,
            });
          }
          if (cmd['row'] != null) {
            sent = r;
            writes++;
            throw PlatformException(code: 'io');
          }
          if (writes == 0) {
            return jsonEncode([
              if (cmd['table'] == 'meal') original,
              if (!buy && cmd['table'] == 'lot') source,
            ]);
          }
          if (cmd['table'] == 'movement') {
            expect(cmd['lot'], purchase['id']);
            return jsonEncode([
              {
                ...purchase['event'],
                'lot': purchase['id'],
                'rev': 1,
                if (mismatch) 'operation': 'other',
              },
            ]);
          }
          return jsonEncode(switch (cmd['table']) {
            'lot' => [
              if (buy)
                {...purchase, 'rev': 1}
              else
                {...source, 'rev': 2, 'remaining': 0},
            ],
            'meal' => [
              if (!buy)
                {
                  ...original,
                  'rev': mismatch ? 3 : 2,
                  'status': 'cook',
                  'receipt': [source],
                },
            ],
            _ => [],
          });
        },
      );
      final epoch = await db.load(profileRevision: 0);
      Future<RowData> confirm() => db.save(
        buy ? 'lot' : 'meal',
        request,
        epoch: epoch,
        today: day,
        action: buy ? 'buy' : 'cook',
      );
      await expectLater(confirm(), throwsFormatException);
      expect(db.notice, contains('неизвестен'));
      await expectLater(db.load(), throwsFormatException);
      expect(db.tables, isEmpty);
      await expectLater(confirm(), throwsFormatException);
      mismatch = false;
      profile++;
      await expectLater(db.load(profileRevision: 0), throwsFormatException);
      expect(db.tables, isEmpty);
      await db.load(profileRevision: 1);
      expect(db.notice, contains('подтверждена'));
      expect(db.rows('lot').single['remaining'], buy ? scale : 0);
      await expectLater(confirm(), throwsFormatException);
      await db.load(profileRevision: 1);
      expect(db.notice, contains('подтверждена'));
      expect(writes, 1);
      final other = KitchenRepository(
        'other',
        send: (g, r) async {
          expect(g, 'other');
          return jsonDecode(r)['table'] == 'clock'
              ? '{"epoch":0,"profile":0}'
              : '[]';
        },
      );
      await other.load();
      expect(other.rows('lot'), isEmpty);
      expect(other.notice, isEmpty);
    });
  }

  for (final buy in [true, false]) {
    for (final commit in [true, false]) {
      test('F7 restart after reserve buy=$buy commit=$commit', () async {
        var writes = 0, settled = 0;
        var state = '';
        String? token;
        final m = meal('meal', day);
        Future<String> transport(String guest, String request) async {
          final cmd = jsonDecode(request);
          expect(guest, 'g');
          if (cmd['table'] == 'clock') {
            return jsonEncode({
              'epoch': state == 'applied' ? 1 : 0,
              'profile': 0,
              'last': {
                'token': token ?? '',
                if (token != null) ...{
                  'state': state,
                  'kind': buy ? 'buy' : 'cook',
                  'base': 0,
                },
              },
            });
          }
          if (cmd['table'] == 'settle') {
            expect(cmd['scope'], guest);
            expect(cmd['token'], token);
            expect(state, 'pending');
            settled++;
            state = 'aborted';
            return '{}';
          }
          if (cmd['row'] != null) {
            expect(cmd['scope'], guest);
            expect(cmd['previous'], '');
            expect(cmd['base'], 0);
            token = cmd['token'];
            expect(token, isNotEmpty);
            writes++;
            state = commit ? 'applied' : 'pending';
            throw PlatformException(code: 'io');
          }
          return jsonEncode([
            if (cmd['table'] == 'lot' && buy && state == 'applied')
              lot('new', 10, day),
            if (cmd['table'] == 'meal' && !buy)
              {
                ...m,
                if (state == 'applied') ...{'status': 'cook', 'rev': 2},
              },
          ]);
        }

        final first = KitchenRepository('g', send: transport);
        final epoch = await first.load();
        await expectLater(
          first.save(
            buy ? 'lot' : 'meal',
            buy
                ? movement(
                    {...fresh(), 'product': 'rice', 'unit': 'г'},
                    'Добавление',
                    10 * scale,
                  )
                : m,
            epoch: epoch,
            action: buy ? 'buy' : 'cook',
            today: day,
          ),
          throwsFormatException,
        );
        // Drop all Dart-side intent metadata by constructing a new repository.
        final reopened = KitchenRepository('g', send: transport);
        await reopened.load();
        await reopened.load();
        expect(reopened.notice, contains(commit ? 'подтверждена' : 'прервана'));
        expect(reopened.notice, contains(buy ? 'Покупка' : 'Готовка'));
        expect(reopened.notice, contains(token!));
        if (buy) {
          expect(reopened.rows('lot'), hasLength(commit ? 1 : 0));
        } else {
          final status = reopened.rows('meal').single['status'];
          expect(status, commit ? 'cook' : 'plan');
        }
        expect(settled, commit ? 0 : 1);
        expect(writes, 1);
      });
    }
  }

  test('F7 identical competing cook cannot prove our token', () async {
    final m = meal('m', day);
    String? body;
    final db = KitchenRepository(
      'g',
      send: (g, r) async {
        final cmd = jsonDecode(r);
        if (cmd['table'] == 'clock') {
          return jsonEncode({
            'epoch': body == null ? 0 : 1,
            'profile': 0,
            if (body != null)
              'last': {
                'token': 'rival',
                'state': 'applied',
                'kind': 'cook',
                'base': 0,
              },
          });
        }
        if (cmd['table'] == 'receipt') {
          expect(cmd['body'], body);
          expect(cmd['token'], isNot('rival'));
          return jsonEncode({'token': cmd['token'], 'state': 'absent'});
        }
        if (cmd['row'] != null) {
          body = r;
          throw PlatformException(code: 'io');
        }
        return jsonEncode([
          if (cmd['table'] == 'meal')
            {
              ...m,
              if (body != null) ...{'rev': 2, 'status': 'cook'},
            },
        ]);
      },
    );
    final epoch = await db.load();
    await expectLater(
      db.save('meal', m, epoch: epoch, today: day, action: 'cook'),
      throwsFormatException,
    );
    await db.load();
    expect(db.notice, contains('Эта операция не применена'));
    expect(db.rows('meal').single['status'], 'cook');
  });

  test('F7 pre-write epoch cannot restore a saved snapshot', () async {
    var epoch = 5;
    final db = KitchenRepository(
      'guest',
      send: (g, r) async {
        final cmd = jsonDecode(r);
        if (cmd['table'] == 'clock') {
          return jsonEncode({'epoch': epoch, 'profile': 1});
        }
        if (cmd['row'] != null) return jsonEncode(cmd['row']);
        return '[]';
      },
    );
    await db.load(profileRevision: 1);
    await db.save('meal', meal('a', day), epoch: 5, today: day);
    await expectLater(db.load(profileRevision: 1), throwsFormatException);
    expect(db.tables, isEmpty);
    epoch++;
    expect(await db.load(profileRevision: 1), 6);
    expect(db.unavailable, isFalse);
  });

  test('Guest revision fence rejects torn reads and stale writes', () async {
    int epoch = 1;
    final db = KitchenRepository(
      'guest',
      send: (g, r) async {
        expect(g, 'guest');
        final cmd = jsonDecode(r);
        if (cmd['table'] == 'clock')
          return jsonEncode({'epoch': epoch++, 'profile': 0});
        if (cmd['row'] != null) {
          expect(cmd['epoch'], 1);
          throw PlatformException(code: 'conflict');
        }
        return '[]';
      },
    );
    await expectLater(db.load(profileRevision: 0), throwsFormatException);
    expect(db.tables, isEmpty);
    await expectLater(
      db.save('meal', meal('x', day), epoch: 1, today: day),
      throwsFormatException,
    );
  });
  for (final shopping in [false, true]) {
    testWidgets(
      shopping
          ? 'Partial purchase, cancel then confirm'
          : 'Cook cancel, stale preview and duplicate tap',
      (t) async {
        final date = localDay();
        var epoch = 0, attempts = 0;
        final m = meal('a', date);
        final lots = [
          lot('12345678', shopping ? 20 : 100, '2099-12-31')..['rev'] = 1,
        ];
        final db = KitchenRepository(
          'guest',
          send: (g, r) async {
            final cmd = jsonDecode(r);
            if (cmd['table'] == 'clock')
              return jsonEncode({'epoch': epoch, 'profile': 0});
            final RowData? row = cmd['row'];
            if (row != null) {
              attempts++;
              expect(cmd['epoch'], epoch++);
              if (shopping) {
                expect(cmd['purchase'], true);
                expect(row['event']['delta'], 30 * scale);
                lots.add(row);
              } else {
                expect(cmd['action'], 'cook');
                expect(row['takes'].single['amount'], 100 * scale);
                if (attempts == 1) throw PlatformException(code: 'conflict');
                m.addAll({'status': 'cook', 'receipt': lots});
              }
              return jsonEncode(row);
            }
            return jsonEncode(switch (cmd['table']) {
              'meal' => [m],
              'lot' => lots,
              'product' => [
                {'id': 'rice', 'name': 'Рис'},
              ],
              _ => [],
            });
          },
        );
        await t.pumpWidget(
          MaterialApp(home: Scaffold(body: Schedule(db, null, 0, shopping))),
        );
        await t.pumpAndSettle();
        Future<void> tap(String label, {bool twice = false}) async {
          final button = find.text(label);
          await t.ensureVisible(button);
          await t.pumpAndSettle();
          await t.tap(button);
          if (twice) await t.tapAt(t.getCenter(button));
          await t.pumpAndSettle();
        }

        if (shopping) {
          await tap('Внести покупку');
          await t.enterText(find.byType(TextFormField).first, '30');
          await t.enterText(find.byType(TextFormField).at(1), '2099-12-31');
          await tap('Проверить покупку');
          await tap('Отмена');
          expect(attempts, 0);
          await tap('Проверить покупку');
          await tap('Подтвердить покупку');
          expect(attempts, 1);
          expect(find.textContaining('не хватает 50 г'), findsOneWidget);
        } else {
          await tap('Готовить');
          await tap('Отмена');
          expect(attempts, 0);
          await tap('Готовить', twice: true);
          await tap('Подтвердить списание', twice: true);
          expect(find.textContaining('подтвердите заново'), findsOneWidget);
          await tap('Готовить');
          await tap('Подтвердить списание', twice: true);
          expect(attempts, 2);
          expect(find.text('Приготовлено'), findsOneWidget);
          expect(find.text('Готовить'), findsNothing);
        }
      },
    );
  }
}
