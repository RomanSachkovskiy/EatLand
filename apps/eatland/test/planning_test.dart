import 'dart:convert';

import 'package:eatland/offline/kitchen.dart';
import 'package:eatland/offline/measures.dart';
import 'package:eatland/offline/planning.dart';
import 'package:eatland/offline/schedule.dart';
import 'package:eatland/offline/profile.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'kitchen_test.dart' show recipe, lot, day;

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

      expect(find.textContaining('не хватает 50 г'), findsOneWidget);
      expect(find.text('Внести покупку'), findsOneWidget);
      expect(
        find.textContaining('Фундук · ограничение профиля'),
        findsOneWidget,
      );
      await tap('Внести покупку');
      await t.enterText(find.byType(TextFormField).first, '20');
      await t.enterText(find.byType(TextFormField).at(1), '2099-12-31');
      await tap('Проверить покупку');
      await tap('Подтвердить покупку');
      expect(writes, 1);
      expect(find.textContaining('не хватает 30 г'), findsOneWidget);
      expect(find.text('Внести покупку'), findsOneWidget);
      expect(find.textContaining('Фундук · исключено 10 г'), findsOneWidget);
      expect(find.textContaining('Рис · исключено 100 г'), findsOneWidget);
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
