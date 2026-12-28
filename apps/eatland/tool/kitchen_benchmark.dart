import 'dart:io';
import 'dart:convert';

import '../lib/offline/measures.dart';

void main() {
  final item = {
    'product': 'a',
    'facts': {
      'id': 'a',
      'name': 'Рис',
      'base': 'г',
      'basis': 100 * scale,
      'ккал': 300 * scale,
    },
    'amount': 10 * scale,
    'unit': 'г',
  };
  final stock = [
    {
      'id': 'one',
      'product': 'a',
      'unit': 'г',
      'remaining': 100 * scale,
      'expiry': '2030-01-01',
      'initial': 100 * scale,
      'minor': 15,
      'currency': 'RUB',
    },
  ];
  for (final n in [100, 1000, 5000, 10000, 50000]) {
    final rows = List.generate(
      n,
      (i) => <String, dynamic>{
        'name': 'Рецепт $i',
        'portions': 1,
        'items': [item],
      },
    );
    final watch = Stopwatch()..start();
    final matches = rows.where((r) => norm(r['name']).contains('99')).length;
    final search = watch.elapsedMicroseconds;
    watch.reset();
    final count = rows
        .where(
          (r) =>
              calculate(r, stock, 1, '2026-01-01', null).status == 'Всё есть',
        )
        .length;
    if (count != n) throw StateError('Unexpected match count');
    print(
      jsonEncode({
        'rows': n,
        'search': search / 1000,
        'matches': matches,
        'match': watch.elapsedMicroseconds / 1000,
        'rss': ProcessInfo.currentRss,
      }),
    );
  }
}
