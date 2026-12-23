import 'dart:convert';

import 'profile.dart';

enum StorageFailure implements Exception {
  unavailable,
  key,
  schema,
  conflict,
  damaged,
  io,
}

typedef Snapshot = ({String guest, int revision, Profile? profile});
typedef StoredGuest = ({String guest, int revision, String? payload});

abstract interface class LocalDatabase {
  Future<StoredGuest?> open({required bool create});
  Future<int> transaction(String guest, int expectedRevision, String payload);
  Future<void> delete(String? guest);
  Future<void> close();
}

abstract interface class GuestRepository {
  Future<Snapshot?> restore();
  Future<Snapshot> enter();
  Future<void> reset(String? guest, {required bool confirmed});
  Future<void> close();
}

abstract interface class ProfileRepository {
  Future<Snapshot> save(Snapshot current, Profile profile);
}

final class LocalRepository implements GuestRepository, ProfileRepository {
  LocalRepository(this.database);

  final LocalDatabase database;

  Snapshot _decode(StoredGuest row) {
    try {
      return (
        guest: row.guest,
        revision: row.revision,
        profile: row.payload == null
            ? null
            : Profile.fromJson(
                jsonDecode(row.payload!) as Map<String, dynamic>,
              ),
      );
    } catch (_) {
      throw StorageFailure.damaged;
    }
  }

  @override
  Future<Snapshot?> restore() async {
    final row = await database.open(create: false);
    return row == null ? null : _decode(row);
  }

  @override
  Future<Snapshot> enter() async {
    final row = await database.open(create: true);
    if (row == null) throw StorageFailure.unavailable;
    return _decode(row);
  }

  @override
  Future<Snapshot> save(Snapshot current, Profile profile) async {
    final revision = await database.transaction(
      current.guest,
      current.revision,
      jsonEncode(profile.toJson()),
    );
    return (guest: current.guest, revision: revision, profile: profile);
  }

  @override
  Future<void> reset(String? guest, {required bool confirmed}) async {
    if (confirmed) await database.delete(guest);
  }

  @override
  Future<void> close() => database.close();
}

// Future features receive a guest scope explicitly and own their domain types.
abstract interface class GuestReader<T> {
  Future<List<T>> read(String guest);
}

abstract interface class Fridge<T> implements GuestReader<T> {}

abstract interface class RecipeCatalog<T> implements GuestReader<T> {}

abstract interface class PersonalRecipes<T> implements GuestReader<T> {}

abstract interface class MealPlans<T> implements GuestReader<T> {}

abstract interface class ShoppingLists<T> implements GuestReader<T> {}

abstract interface class Planner<Input, Draft> {
  Future<Draft> propose(String guest, Input input);
}
