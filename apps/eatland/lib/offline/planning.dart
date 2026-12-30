import 'measures.dart';
import 'profile.dart';

const slots = ['Завтрак', 'Обед', 'Ужин', 'Перекус'];
String shift(String day, int days) =>
    dateKey(calendar(day).add(Duration(days: days)));

/// Keep requirements rational. Only quantize the physical withdrawal, explicitly
/// shown in the confirmation. A fraction of an indivisible piece uses a piece.
int withdrawal(Q amount, String unit) {
  final step = unit == 'шт' ? scale : 1;
  final count = amount * Q(scale, step);
  return ((count.n + count.d - BigInt.one) ~/ count.d).toInt() * step;
}

class Dish {
  Dish(this.row, this.estimate, this.takes);
  final RowData row;
  final Estimate estimate;
  final List<RowData> takes;
  bool get ready =>
      !estimate.blocked &&
      takes.isNotEmpty &&
      !estimate.needs.any((n) => !n.optional && n.deficit.positive);
}

void mergeEstimate(Estimate into, Estimate part) {
  into.known.addAll(part.known);
  into.warnings.addAll(part.warnings);
  into.blocked |= part.blocked;
  into.partialPrice |= part.partialPrice;
  into.estimated |= part.estimated;
  for (final k in nutrients) {
    into.totals[k] = into.totals[k]! + part.totals[k]!;
    into.missing[k]!.addAll(part.missing[k]!);
  }
  for (final e in part.costs.entries) {
    into.costs[e.key] = (into.costs[e.key] ?? Q(0)) + e.value;
  }
}

class Menu {
  final dishes = <Dish>[];
  final shopping = <Need>[];
  final restricted = <Need>[];
  final totals = Estimate();

  Menu(
    Iterable<RowData> meals,
    List<RowData> lots,
    String today,
    Profile? profile, {
    List<RowData> products = const [],
  }) {
    final current = <String, RowData>{for (final p in products) p['id']: p};
    final rows = meals.where((m) => m['status'] != 'delete').toList()
      ..sort((a, b) {
        final d = (a['day'] as String).compareTo(b['day']);
        if (d != 0) return d;
        final s = slots.indexOf(a['slot']).compareTo(slots.indexOf(b['slot']));
        return s != 0 ? s : (a['id'] as String).compareTo(b['id']);
      });
    final left = <String, Q>{};
    final stock = {for (final l in lots) l['id']: l};
    for (final m in rows) {
      final cooked = m['status'] == 'cook';
      final String day = m['day'];
      final e = calculate(
        m['recipe'],
        cooked ? List<RowData>.from(m['receipt']) : lots,
        m['portions'],
        cooked || day.compareTo(today) > 0 ? day : today,
        profile,
        balance: cooked ? null : left,
        current: cooked ? const {} : current,
        optionalOnly: false,
      );
      final takes = <RowData>[];
      if (!cooked) {
        final destination = e.blocked ? restricted : shopping;
        for (final draw in e.draws.entries) {
          final lot = stock[draw.key]!;
          final amount = withdrawal(draw.value, lot['unit']);
          final extra = quantity(amount) - draw.value;
          left[draw.key] = left[draw.key]! - extra;
          if (extra.positive) {
            e.warnings.add('Списание округлено вверх до точности партии');
          }
          takes.add({'id': draw.key, 'rev': lot['rev'], 'amount': amount});
        }
        for (final n in e.needs) {
          final same = destination.where((x) => x.id == n.id);
          final group = same
              .where((x) => convert(Q(1), n.unit, x.unit, n.facts) != null)
              .firstOrNull;
          final dest = group ?? Need(n.id, n.name, n.unit, false, n.facts);
          if (group == null) {
            if (same.isNotEmpty) dest.reasons.add('нет коэффициента');
            destination.add(dest);
          }
          final f = convert(Q(1), n.unit, dest.unit, n.facts)!;
          dest.required = dest.required + n.required * f;
          dest.used = dest.used + n.used * f;
          dest.available = dest.used;
          dest.reasons.addAll(n.reasons);
          dest.excluded += n.excluded;
        }
      }
      // Charge the actual quantity displayed for withdrawal, including rounding.
      e.costs.clear();
      final allocated = cooked
          ? List<RowData>.from(m['receipt'])
          : [
              for (final t in takes)
                {...stock[t['id']]!, 'remaining': t['amount']},
            ];
      for (final lot in allocated) {
        if (lot['minor'] == null) continue;
        final String currency = lot['currency'];
        e.costs[currency] =
            (e.costs[currency] ?? Q(0)) +
            Q(lot['minor']) * Q(lot['remaining'], lot['initial']);
      }
      final optional = calculate(
        m['recipe'],
        [],
        m['portions'],
        day,
        profile,
        optionalOnly: true,
      );
      if (optional.needs.isNotEmpty) {
        e.warnings.add(
          'По желанию, вне расчёта: ${optional.needs.map((n) => n.name).join(", ")}',
        );
        e.warnings.addAll(optional.warnings);
      }
      mergeEstimate(totals, e);
      dishes.add(Dish(m, e, takes));
    }
  }
}
