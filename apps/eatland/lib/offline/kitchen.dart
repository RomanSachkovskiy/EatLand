import 'dart:async';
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

class _Write {
  _Write(this.table, this.row, this.action, this.token, this.body);
  final String table, action, token, body;
  final RowData row;
}

class StaleProfile extends FormatException {
  const StaleProfile() : super('Профиль изменён. Откройте данные заново.');
}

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
  Map<String, RowData> get products => {
    for (final p in rows('product')) p['id']: p,
  };

  Completer<void>? _reading;
  bool _busy = false;
  bool _invalid = false;
  int? _epoch, _profile;
  int _minimumEpoch = 0;
  _Write? _pending;
  String _last = '';
  String? _rejected;
  bool _confirmed = false;
  String _recovery = '';
  String notice = '';
  bool get unavailable => _invalid || _busy;

  void _invalidate() {
    tables.clear();
    _epoch = null;
    _invalid = true;
  }

  Future<int> load({int? profileRevision}) async {
    // Back can mount a new section before the old read finishes. Wait for
    // reads only, then obtain a fresh snapshot with the caller's own fence.
    while (_reading != null) {
      await _reading!.future;
    }
    if (_busy) throw const FormatException('Идёт сверка данных.');
    final reading = Completer<void>();
    _reading = reading;
    _busy = true;
    try {
      return await _refresh(profileRevision);
    } finally {
      _busy = false;
      _reading = null;
      reading.complete();
    }
  }

  Future<List<RowData>> _all(String table, {String? lot}) async {
    final records = <RowData>[];
    while (true) {
      final batch = await page(table, offset: records.length, lot: lot);
      records.addAll(batch);
      if (batch.length < 64) return records;
    }
  }

  Future<int> _refresh(int? profileRevision) async {
    try {
      return await _readSnapshot(profileRevision);
    } catch (_) {
      if (_confirmed) {
        _recovery = 'Запись сохранена. Данные сверены, не повторяйте операцию.';
      }
      rethrow;
    }
  }

  Future<int> _readSnapshot(int? profileRevision) async {
    _invalidate();
    var before = await clock();
    if (before['last']?['state'] == 'pending') {
      // Only fence the observed reservation. Never retry its mutation.
      await send(
        guest,
        jsonEncode({
          'table': 'settle',
          'scope': guest,
          'token': before['last']['token'],
        }),
      );
      before = await clock();
    }
    final RowData last = before['last'] ?? <String, dynamic>{};
    final String token = last['token'] ?? '';
    if (token.isNotEmpty &&
        last['state'] != 'applied' &&
        last['state'] != 'aborted') {
      throw const FormatException('Сначала сверьте последнюю операцию.');
    }
    final int epoch = before['epoch'];
    final int profile = before['profile'];
    if (token.isNotEmpty &&
        (last['base'] is! int ||
            last['base'] > epoch ||
            last['state'] == 'applied' && last['base'] == epoch)) {
      throw const FormatException('Проверьте ревизию последней операции.');
    }
    if (epoch < _minimumEpoch) {
      throw const FormatException('Снимок устарел. Повторите чтение.');
    }
    if (profileRevision != null && profile != profileRevision) {
      throw const StaleProfile();
    }
    final snapshot = <String, List<RowData>>{};
    for (final table in ['product', 'lot', 'recipe', 'setting', 'meal']) {
      snapshot[table] = await _all(table);
    }
    final pending = _pending;
    var outcome = _recovery;
    if (pending != null) {
      outcome = await _readBack(pending, snapshot, epoch);
    } else if (_rejected != null && token != _last && token != _rejected) {
      outcome = 'Запись отклонена. Проверьте результат другой операции.';
    } else if (_rejected == null && token.isNotEmpty && token != _last) {
      final kind = switch (last['kind']) {
        'buy' => 'Покупка',
        'cook' => 'Готовка',
        _ => 'Запись',
      };
      final result = last['state'] == 'applied'
          ? '$kind подтверждена. Не повторяйте операцию.'
          : '$kind прервана. Изменения не применены.';
      outcome = 'Последняя операция гостя · $token. $result';
    }
    final after = await clock();
    if (after['epoch'] != epoch ||
        after['profile'] != profile ||
        (after['last']?['token'] ?? '') != token ||
        after['last']?['state'] != last['state']) {
      throw const FormatException('Данные изменились. Обновите список.');
    }
    _last = token;
    _rejected = null;
    tables.addAll(snapshot);
    _minimumEpoch = epoch;
    _epoch = epoch;
    _profile = profile;
    _invalid = false;
    _pending = null;
    _confirmed = false;
    // Keep the result through section changes until a new write starts.
    _recovery = outcome;
    notice = outcome;
    return epoch;
  }

  // Read only. Never replay a command or mint a new operation on retry.
  Future<String> _readBack(
    _Write write,
    Map<String, List<RowData>> snapshot,
    int epoch,
  ) async {
    final RowData proof = jsonDecode(
      await send(
        guest,
        jsonEncode({
          'table': 'receipt',
          'scope': guest,
          'token': write.token,
          'body': write.body,
        }),
      ),
    );
    if (proof['token'] != write.token) {
      throw const FormatException('Идентификатор операции не совпадает.');
    }
    if (proof['state'] == 'absent' || proof['state'] == 'aborted') {
      return 'Ответ потерян. Эта операция не применена.';
    }
    if (proof['state'] != 'applied' ||
        proof['base'] != jsonDecode(write.body)['base'] ||
        proof['base'] >= epoch) {
      throw const FormatException('Сверка операции не завершена.');
    }
    final row = write.row;
    final id = row['id'];
    final rows = snapshot[write.table]!;
    final found = rows.where((r) => r['id'] == id).firstOrNull;
    final rev = row['rev'] as int;
    const applied = 'Ответ потерян. Запись подтверждена, не повторяйте её.';
    // A later edit can supersede the visible row, never the exact receipt.
    if (proof['base'] + 1 < epoch) return applied;
    if (write.table == 'lot') {
      final String operation = row['event']['operation'];
      final events = await _all('movement', lot: id);
      for (final event in events) {
        if (event['operation'] == operation &&
            event['lot'] == id &&
            event['rev'] == rev + 1 &&
            event['delta'] == row['event']['delta'] &&
            event['type'] == row['event']['type'] &&
            found != null &&
            found['product'] == row['product'] &&
            found['rev'] >= rev + 1) {
          return applied;
        }
      }
    }
    if (write.table == 'meal' &&
        found != null &&
        found['rev'] == rev + 1 &&
        found['version'] == row['version'] &&
        found['day'] == row['day'] &&
        found['slot'] == row['slot'] &&
        found['portions'] == row['portions'] &&
        found['status'] == write.action) {
      if (write.action != 'cook') return applied;
      final receipt = List<RowData>.from(found['receipt']);
      final takes = List<RowData>.from(row['takes']);
      final lots = {for (final l in snapshot['lot']!) l['id']: l};
      bool matches(int i) {
        final t = takes[i], r = receipt[i], lot = lots[t['id']];
        return r['id'] == t['id'] &&
            r['rev'] == t['rev'] &&
            r['remaining'] == t['amount'] &&
            lot != null &&
            lot['rev'] > t['rev'];
      }

      if (takes.isNotEmpty &&
          takes.length == receipt.length &&
          Iterable<int>.generate(takes.length).every(matches)) {
        return applied;
      }
    }
    if (write.table == 'lot' || write.table == 'meal') {
      throw const FormatException(
        'Результат не подтверждён. Не повторяйте операцию.',
      );
    }
    return applied;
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
    if (unavailable) {
      throw FormatException(
        notice.isEmpty ? 'Сначала обновите данные.' : notice,
      );
    }
    if (epoch != null && epoch != _epoch) {
      throw const FormatException('Сначала обновите данные.');
    }
    if (table == 'lot') {
      final active = positions;
      if (row['remaining'] > 0 &&
          !active.contains(row['product']) &&
          active.length >= capacity)
        throw FormatException('Лимит: $capacity позиций. Освободите место.');
    }
    final token = newLocalId();
    final body = jsonEncode({
      'scope': guest,
      'token': token,
      'previous': _last,
      'base': _epoch ?? _minimumEpoch,
      'table': table,
      'row': row,
      'edit': edit,
      if (epoch != null) ...{
        'epoch': epoch,
        'today': today,
        'action': action,
        'purchase': table == 'lot',
      },
    });
    final write = _Write(table, cloneRow(row), action, token, body);
    _busy = true;
    _invalidate();
    _recovery = '';
    notice = 'Результат неизвестен. Сначала сверьте данные.';
    _pending = write;
    try {
      final RowData saved = jsonDecode(await send(guest, body));
      _last = token;
      _pending = null;
      _confirmed = true;
      _minimumEpoch++;
      notice = 'Запись сохранена. Обновите данные, не повторяйте операцию.';
      // Schedule refreshes all tables with its own profile fence.
      if (epoch == null) await _refresh(_profile);
      return saved;
    } on PlatformException catch (e) {
      if (_pending != null) {
        final reason = switch (e.code) {
          'conflict' => 'Запись изменилась. Откройте раздел заново.',
          'limit' => 'Достигнут лимит позиций',
          'stock' => 'Сначала спишите остатки продукта',
          _ => null,
        };
        if (reason != null) {
          _rejected = token;
          _pending = null;
          notice = reason;
        }
      }
      throw FormatException(notice);
    } catch (_) {
      throw FormatException(notice);
    } finally {
      _busy = false;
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
