import 'dart:convert';

import 'package:flutter/services.dart';

import 'channel.dart';
import 'profile.dart';
import 'measures.dart';

RowData fresh() => {'id': newLocalId(), 'rev': 0};
RowData cloneRow(RowData row) => jsonDecode(jsonEncode(row));
typedef Transport = Future<String> Function(String guest, String request);
Future<String> _send(String guest, String request) async =>
    (await AndroidDatabase.channel.invokeMethod<String>('kitchen', {
      'guest': guest,
      'request': request,
    }))!;

class KitchenRepository {
  KitchenRepository(
    this.guest, {
    this.send = _send,
    this.verifiedPremium = false,
  });
  final String guest;
  final Transport send;
  final bool verifiedPremium;
  int get capacity => verifiedPremium ? 200 : 10;
  final tables = <String, List<RowData>>{};
  List<RowData> rows(String table) => tables[table] ?? [];
  Future<List<RowData>> page(
    String table, {
    int offset = 0,
    String? lot,
  }) async {
    final data = await send(
      guest,
      jsonEncode({'table': table, 'offset': offset, 'lot': lot}),
    );
    return List<RowData>.from(jsonDecode(data));
  }

  Future<RowData> clock() async =>
      jsonDecode(await send(guest, jsonEncode({'table': 'clock'})));
  Future<int?> load({int? profileRevision}) async {
    final before = profileRevision == null ? null : await clock();
    final snapshot = <String, List<RowData>>{};
    for (final table in [
      'product',
      'lot',
      'recipe',
      'setting',
      if (before != null) 'meal',
    ]) {
      final records = <RowData>[];
      while (true) {
        final batch = await page(table, offset: records.length);
        records.addAll(batch);
        if (batch.length < 64) break;
      }
      snapshot[table] = records;
    }
    if (before != null) {
      if (before['profile'] != profileRevision)
        throw const FormatException(
          'Профиль изменён. Откройте приложение заново.',
        );
      if ((await clock())['epoch'] != before['epoch'])
        throw const FormatException('Данные изменились. Обновите список.');
    }
    tables.addAll(snapshot);
    return before?['epoch'];
  }

  int get threshold => rows('setting').firstOrNull?['days'] ?? 3;
  Set<String> get positions =>
      rows('lot')
          .where((l) => l['remaining'] > 0)
          .map<String>((l) => l['product'])
          .toSet();
  Future<RowData> save(
    String table,
    RowData row, {
    bool edit = false,
    int? epoch,
    String? today,
    String action = 'plan',
  }) async {
    if (table == 'lot') {
      final active = positions;
      if (row['remaining'] > 0 &&
          !active.contains(row['product']) &&
          active.length >= capacity)
        throw FormatException('Лимит: $capacity позиций. Освободите место.');
    }
    try {
      final RowData saved = jsonDecode(
        await send(
          guest,
          jsonEncode({
            'table': table,
            'row': row,
            'edit': edit,
            if (epoch != null) ...{
              'epoch': epoch,
              'today': today,
              'action': action,
              'purchase': table == 'lot',
            },
          }),
        ),
      );
      final list = tables.putIfAbsent(table, () => []);
      final index = list.indexWhere((e) => e['id'] == saved['id']);
      if (index < 0) {
        list.add(saved);
      } else {
        list[index] = saved;
      }
      return saved;
    } on PlatformException catch (e) {
      throw FormatException(switch (e.code) {
        'conflict' => 'Запись изменилась. Откройте раздел заново.',
        'limit' => 'Достигнут лимит позиций',
        'stock' => 'Сначала спишите остатки продукта',
        _ => 'Не удалось сохранить. Повторите попытку.',
      });
    }
  }
}

RowData movement(RowData lot, String type, int amount) {
  final int old = lot['remaining'] ?? 0;
  final next = switch (type) {
    'Расход' || 'Порча' => old - amount,
    'Пополнение' => old + amount,
    _ => amount,
  };
  if (next < 0 || next > maxRaw)
    throw const FormatException('Проверьте остаток и количество');
  return {
    ...lot,
    'remaining': next,
    'initial': lot['initial'] ?? next,
    'event': {
      ...fresh(),
      'operation': newLocalId(),
      'type': type,
      'delta': next - old,
    },
  };
}
