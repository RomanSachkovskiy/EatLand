import 'dart:math';

enum Preference { cuisines, exclusions, allergens, appliances, stores, goals }

enum Limit { dishMinutes, dayMinutes, weekMinutes, portions, batchDays }

enum Units { metric, imperial }

enum Variety { familiar, balanced, varied }

String newLocalId() {
  final random = Random.secure();
  final bytes = List.generate(16, (_) => random.nextInt(256));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  final hex = bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join();
  return '${hex.substring(0, 8)}-${hex.substring(8, 12)}-'
      '${hex.substring(12, 16)}-${hex.substring(16, 20)}-${hex.substring(20)}';
}

final class Member {
  const Member(this.id, this.name);

  final String id;
  final String? name;
}

final class Budget {
  const Budget(this.minor, this.currency);

  final int minor;
  final String currency;

  static const currencies = ['RUB', 'EUR', 'USD'];

  factory Budget.parse(String input, String currency) {
    final parts = input.trim().replaceAll(',', '.').split('.');
    if (!RegExp(r'^\d{1,12}([.,]\d{1,2})?$').hasMatch(input.trim()) ||
        !currencies.contains(currency)) {
      throw const FormatException();
    }
    final cents = parts.length == 1
        ? 0
        : int.parse(parts.last.padRight(2, '0'));
    return Budget(int.parse(parts.first) * 100 + cents, currency);
  }

  String get amount =>
      '${minor ~/ 100},${(minor % 100).toString().padLeft(2, '0')}';
}

final class Profile {
  Profile({
    List<Member>? members,
    Map<Preference, List<String>> preferences = const {},
    Map<Limit, int> limits = const {},
    this.budget,
    this.units,
    this.variety,
    this.useFridge,
  }) : members = members == null ? null : List.unmodifiable(members),
       preferences = Map.unmodifiable({
         for (final entry in preferences.entries)
           entry.key: List<String>.unmodifiable(entry.value),
       }),
       limits = Map.unmodifiable(limits) {
    bool invalid(String s) => s.trim().isEmpty || s.length > 120;
    if (members != null &&
        (members.isEmpty ||
            members.length > 100 ||
            members.map((m) => m.id).toSet().length != members.length ||
            members.any(
              (m) => invalid(m.id) || (m.name != null && invalid(m.name!)),
            ))) {
      throw const FormatException('members');
    }
    for (final list in preferences.values) {
      if (list.length > 100 || list.any(invalid)) {
        throw const FormatException('preferences');
      }
    }
    for (final entry in limits.entries) {
      if (entry.value < 1 || entry.value > maximum(entry.key)) {
        throw const FormatException('limits');
      }
    }
    if (budget != null &&
        (budget!.minor < 0 ||
            budget!.minor > 99999999999999 ||
            !Budget.currencies.contains(budget!.currency))) {
      throw const FormatException('budget');
    }
  }

  // Absent means unknown. An empty preference list means explicitly none.
  final List<Member>? members;
  final Map<Preference, List<String>> preferences;
  final Map<Limit, int> limits;
  final Budget? budget;
  final Units? units;
  final Variety? variety;
  final bool? useFridge;

  static int maximum(Limit field) => switch (field) {
    Limit.dishMinutes || Limit.dayMinutes => 1440,
    Limit.weekMinutes => 10080,
    Limit.portions => 1000,
    Limit.batchDays => 7,
  };

  Map<String, Object?> toJson() => {
    'members': members?.map((m) => {'id': m.id, 'name': m.name}).toList(),
    'preferences': {for (final p in preferences.keys) p.name: preferences[p]},
    'limits': {for (final l in limits.keys) l.name: limits[l]},
    'minor': budget?.minor,
    'currency': budget?.currency,
    'units': units?.name,
    'variety': variety?.name,
    'fridge': useFridge,
  };

  factory Profile.fromJson(Map<String, dynamic> data) {
    final preferences = data['preferences'] as Map<String, dynamic>;
    final limits = data['limits'] as Map<String, dynamic>;
    return Profile(
      members: (data['members'] as List?)?.map((m) {
        return Member(m['id'] as String, m['name'] as String?);
      }).toList(),
      preferences: {
        for (final p in preferences.keys)
          Preference.values.byName(p): List<String>.from(
            preferences[p] as List,
          ),
      },
      limits: {
        for (final l in limits.keys) Limit.values.byName(l): limits[l] as int,
      },
      budget: data['minor'] == null
          ? null
          : Budget(data['minor'] as int, data['currency'] as String),
      units: data['units'] == null ? null : Units.values.byName(data['units']),
      variety: data['variety'] == null
          ? null
          : Variety.values.byName(data['variety']),
      useFridge: data['fridge'] as bool?,
    );
  }
}
