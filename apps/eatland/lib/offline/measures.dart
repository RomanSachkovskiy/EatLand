import 'profile.dart';

typedef RowData = Map<String, dynamic>;
const units = ['мг', 'г', 'кг', 'мл', 'л', 'шт'];
const nutrients = ['ккал', 'Белки', 'Жиры', 'Углеводы'];
const scale = 1000000;
const maxRaw = 999999999999999;
String norm(String name) => name
    .trim()
    .toLowerCase()
    .replaceAll('ё', 'е')
    .replaceAll(RegExp(r'\s+'), ' ');
String dateKey(DateTime day) => day.toIso8601String().substring(0, 10);
DateTime calendar(String value) {
  final d = DateTime.tryParse('${value}T00:00:00Z');
  if (d == null || dateKey(d) != value)
    throw const FormatException('Введите дату ГГГГ-ММ-ДД');
  return d;
}

String freshness(RowData lot, String today, int threshold) {
  if (lot['remaining'] == 0) return 'Запас закончился';
  final date = lot['expiry'] ?? '';
  if (date == '') return 'Срок неизвестен';
  final days = calendar(date).difference(calendar(today)).inDays;
  return days < 0
      ? 'Истёк'
      : days == 0
      ? 'Сегодня'
      : days <= threshold
      ? 'Скоро истекает'
      : 'Актуален';
}

int raw(String text, {bool zero = false, String? unit}) {
  final s = text.trim().replaceAll(',', '.');
  if (!RegExp(r'^\d{1,9}(\.\d{1,6})?$').hasMatch(s))
    throw const FormatException('Число до 9 цифр и до 6 знаков после запятой');
  final parts = s.split('.');
  final n =
      int.parse(parts.first) * scale +
      (parts.length == 2 ? int.parse(parts.last.padRight(6, '0')) : 0);
  if (!zero && n == 0)
    throw const FormatException('Нужно положительное количество');
  if (unit == 'шт' && n % scale != 0)
    throw const FormatException('Укажите целое число штук');
  return n;
}

/// Reduced ratios. Only UI formatting rounds, never stock allocation.
class Q implements Comparable<Q> {
  final BigInt n, d;
  Q._(this.n, this.d);
  factory Q(int n, [int d = 1]) => Q.reduce(BigInt.from(n), BigInt.from(d));
  factory Q.reduce(BigInt n, BigInt d) {
    if (d <= BigInt.zero) throw const FormatException('Недопустимый делитель');
    final g = n.gcd(d);
    return Q._(n ~/ g, d ~/ g);
  }
  Q operator +(Q q) => Q.reduce(n * q.d + q.n * d, d * q.d);
  Q operator -(Q q) => Q.reduce(n * q.d - q.n * d, d * q.d);
  Q operator *(Q q) => Q.reduce(n * q.n, d * q.d);
  Q operator /(Q q) => Q.reduce(n * q.d, d * q.n);
  @override
  int compareTo(Q other) => (n * other.d).compareTo(other.n * d);
  bool get positive => n > BigInt.zero;
  String show([int precision = 6]) {
    final f = BigInt.from(10).pow(precision);
    final v = (n.abs() * f + d ~/ BigInt.two) ~/ d;
    if (v == BigInt.zero && positive)
      return '<0,${"1".padLeft(precision, "0")}';
    final s = (v % f)
        .toString()
        .padLeft(precision, '0')
        .replaceFirst(RegExp(r'0+$'), '');
    return '${n.isNegative ? "−" : ""}${v ~/ f}${s.isEmpty ? "" : ",$s"}';
  }
}

Q quantity(int value) => Q(value, scale);
Q? convert(Q q, String from, String to, RowData p) {
  const factors = {
    'мг': 1,
    'г': 1000,
    'кг': 1000000,
    'мл': 1,
    'л': 1000,
    'шт': 1,
  };
  int group(String u) => switch (u) {
    'шт' => 2,
    'мл' || 'л' => 1,
    _ => 0,
  };
  if (!units.contains(from) || !units.contains(to))
    throw const FormatException('Проверьте единицы');
  Q? weight(int g) => switch (g) {
    0 => Q(1, 1000),
    1 => p['density'] == null ? null : quantity(p['density']),
    _ => p['piece'] == null ? null : quantity(p['piece']),
  };
  final base = q * Q(factors[from]!, factors[to]!);
  if (group(from) == group(to)) return base;
  final a = weight(group(from)), b = weight(group(to));
  return a == null || b == null ? null : base * a / b;
}

class Need {
  Need(this.id, this.name, this.unit, this.optional, this.facts);
  final String id, name, unit;
  final bool optional;
  final RowData facts;
  Q required = Q(0), available = Q(0), used = Q(0);
  final reasons = <String>{};
  bool get uncertain =>
      reasons.contains('неизвестен срок') ||
      reasons.contains('нет коэффициента');
  int excluded = 0;
  // A separate physical quantity, accumulated once per dish in Menu.
  Q purchase = Q(0);
  bool conservative = false;
  bool get exceedsLot => purchase.compareTo(quantity(maxRaw)) > 0;
  Q get deficit => required - used;
  String get summary =>
      '$name · ${optional ? "по желанию · " : ""}нужно ${required.show()} $unit, есть ${available.show()} $unit'
      '${deficit.positive ? ", не хватает ${deficit.show()} $unit" : ""}'
      '${reasons.isEmpty ? "" : " · ${reasons.join(", ")}"}'
      '${excluded == 0 ? "" : " · исключено партий: $excluded"}';
}

class Estimate {
  final draws = <String, Q>{};
  final needs = <Need>[];
  final known = <String>{};
  final totals = {for (final n in nutrients) n: Q(0)};
  final missing = {for (final n in nutrients) n: <String>{}};
  final warnings = <String>{};
  final costs = <String, Q>{};
  bool partialPrice = false, estimated = false;
  int get shortCount => needs
      .where((n) => !n.optional && n.deficit.positive && !n.uncertain)
      .length;
  bool get incomplete =>
      needs.any((n) => !n.optional && n.uncertain && n.deficit.positive);
  bool blocked = false, optionalRisk = false;
  String get status => blocked
      ? 'Ограничения профиля'
      : optionalRisk
      ? 'Проверьте ингредиенты по желанию'
      : incomplete
      ? 'Недостаточно данных'
      : shortCount == 0
      ? 'Всё есть'
      : 'Не хватает: $shortCount';
  String price(Q factor) =>
      'Стоимость: ${costs.isEmpty ? "неизвестна" : costs.entries.map((e) => "${(e.value * factor / Q(100)).show(2)} ${e.key}").join(" + ")}${estimated ? " · оценка" : ""}${partialPrice ? " · неполная сумма" : ""}';
}

Estimate calculate(
  RowData recipe,
  Iterable<RowData> lots,
  int portions,
  String today,
  Profile? profile, {
  Map<String, Q>? balance,
  Map<String, RowData> current = const {},
  bool? optionalOnly,
}) {
  final result = Estimate();
  final ratio = Q(portions, recipe['portions']);
  final allergies = profile?.preferences[Preference.allergens]
      ?.map(norm)
      .toSet();
  final excluded =
      profile?.preferences[Preference.exclusions]?.map(norm).toSet() ?? {};
  void checkRestrictions(RowData facts, bool optional) {
    void restrict() {
      if (optional) {
        result.optionalRisk = true;
      } else {
        result.blocked = true;
      }
    }

    final String name = facts['name'];
    final label = optional ? '$name (по желанию)' : name;
    if (facts['deleted'] == true) {
      restrict();
      result.warnings.add('$label · продукт удалён, обновите рецепт');
    }
    final allergens = (facts['allergens'] as String? ?? '')
        .split(',')
        .map(norm)
        .where((a) => a.isNotEmpty)
        .toSet();
    if (excluded.contains(norm(name)) ||
        allergies != null && allergens.intersection(allergies).isNotEmpty) {
      restrict();
      result.warnings.add('$label · ограничение профиля');
    }
    if (facts['known'] != true || allergies == null) {
      result.warnings.add('$label · состав или ограничения не подтверждены');
      if (facts['known'] != true &&
          ((allergies?.isNotEmpty ?? false) || excluded.isNotEmpty))
        restrict();
    }
  }

  for (final RowData item in recipe['items']) {
    if (optionalOnly != null && (item['optional'] == true) != optionalOnly)
      continue;
    final RowData facts = item['facts'];
    final String unit = item['unit'], name = facts['name'];
    final amount = quantity(item['amount']) * ratio;
    final optional = item['optional'] == true;
    checkRestrictions(facts, optional);
    final product = current[facts['id']];
    if (product != null) checkRestrictions(product, optional);
    final basis = convert(amount, unit, facts['base'], facts);
    for (final key in nutrients) {
      if (basis == null || facts[key] == null) {
        result.missing[key]!.add(name);
      } else {
        result.known.add(key);
        result.totals[key] =
            result.totals[key]! +
            basis * quantity(facts[key]) / quantity(facts['basis']);
      }
    }
    final group = result.needs
        .where(
          (n) =>
              n.id == facts['id'] &&
              n.optional == optional &&
              convert(amount, unit, n.unit, facts) != null,
        )
        .firstOrNull;
    final need = group ?? Need(facts['id'], name, unit, optional, facts);
    if (group == null) result.needs.add(need);
    need.required = need.required + convert(amount, unit, need.unit, facts)!;
  }
  // A restricted dish keeps its requirements for display but has no claim on stock.
  if (balance != null && result.blocked) {
    result.partialPrice = true;
    return result;
  }
  final left = balance ?? <String, Q>{};
  String expiry(RowData lot) =>
      (lot['expiry'] ?? '') == '' ? '9999-12-31' : lot['expiry'];
  final sorted = lots.toList()
    ..sort((a, b) {
      final cmp = expiry(a).compareTo(expiry(b));
      return cmp == 0 ? (a['id'] as String).compareTo(b['id']) : cmp;
    });
  for (final optional in [false, true]) {
    for (final n in result.needs.where((n) => n.optional == optional)) {
      for (final lot in sorted.where((l) => l['product'] == n.id)) {
        final String id = lot['id'];
        if (lot['remaining'] <= 0 || expiry(lot).compareTo(today) < 0) {
          n.reasons.add(
            lot['remaining'] <= 0 ? 'запас исчерпан' : 'срок истёк',
          );
          n.excluded++;
          continue;
        }
        final factor = convert(Q(1), lot['unit'], n.unit, n.facts);
        if (factor == null || (lot['expiry'] ?? '') == '') {
          if (factor == null) n.reasons.add('нет коэффициента');
          if ((lot['expiry'] ?? '') == '') n.reasons.add('неизвестен срок');
          n.excluded++;
          continue;
        }
        final stock = left[id] ?? quantity(lot['remaining']);
        final available = stock * factor;
        n.available = n.available + available;
        if (!n.deficit.positive || !available.positive) continue;
        final take = available.compareTo(n.deficit) > 0 ? n.deficit : available;
        n.used = n.used + take;
        left[id] = stock - take / factor;
        result.draws[id] = (result.draws[id] ?? Q(0)) + take / factor;
        if (lot['minor'] == null) {
          result.partialPrice = true;
        } else {
          final String currency = lot['currency'];
          result.estimated |= lot['priceKind'] == 'Оценка';
          result.costs[currency] =
              (result.costs[currency] ?? Q(0)) +
              Q(lot['minor']) * take / factor / quantity(lot['initial']);
        }
      }
      if (n.deficit.positive) result.partialPrice = true;
    }
  }
  return result;
}
