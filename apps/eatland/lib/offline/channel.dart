import 'package:flutter/services.dart';

import 'repository.dart';

final class AndroidDatabase implements LocalDatabase {
  static const channel = MethodChannel('eatland/local/v1');

  Future<T?> _call<T>(String method, [Map<String, Object?>? args]) async {
    try {
      return await channel.invokeMethod<T>(method, args);
    } on MissingPluginException {
      throw StorageFailure.unavailable;
    } on PlatformException catch (error) {
      throw StorageFailure.values.firstWhere(
        (f) => f.name == error.code,
        orElse: () => StorageFailure.io,
      );
    }
  }

  @override
  Future<StoredGuest?> open({required bool create}) async {
    final row = await _call<Map<Object?, Object?>>('open', {'create': create});
    if (row == null) return null;
    return (
      guest: row['guest'] as String,
      revision: row['revision'] as int,
      payload: row['payload'] as String?,
    );
  }

  @override
  Future<int> transaction(
    String guest,
    int expectedRevision,
    String payload,
  ) async {
    final revision = await _call<int>('save', {
      'guest': guest,
      'revision': expectedRevision,
      'payload': payload,
    });
    if (revision == null) throw StorageFailure.io;
    return revision;
  }

  @override
  Future<void> delete(String? guest) => _call<void>('delete', {'guest': guest});

  @override
  Future<void> close() => _call<void>('close');
}
