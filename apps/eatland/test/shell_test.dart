import 'dart:async';

import 'package:eatland/main.dart';
import 'package:eatland/public_api.dart';
import 'package:flutter_test/flutter_test.dart';

class DeferredBackend implements BackendProbe {
  final result = Completer<BackendState>();

  @override
  Future<BackendState> check() => result.future;
}

void main() {
  test('API configuration accepts an HTTPS origin only', () {
    expect(publicOrigin('https://api.example.test')?.host, 'api.example.test');
    for (final invalid in [
      '',
      'http://api.example.test',
      'https://token@api.example.test',
      'https://api.example.test/path',
      'https://api.example.test/?token=sample',
      'https://api.example.test/#sample',
    ]) {
      expect(publicOrigin(invalid), isNull);
    }
  });

  testWidgets('backend failure and navigation remain usable', (tester) async {
    final backend = DeferredBackend();
    await tester.pumpWidget(EatLandApp(backend: backend));
    expect(find.bySemanticsLabel('Checking backend'), findsOneWidget);
    backend.result.completeError(StateError('private error detail'));
    await tester.pumpAndSettle();
    expect(find.text('Unable to connect to the backend'), findsOneWidget);
    expect(find.textContaining('private error detail'), findsNothing);
    await tester.tap(find.text('About'));
    await tester.pumpAndSettle();
    expect(find.text('Android and Web client infrastructure.'), findsOneWidget);
    expect(find.text('Premium'), findsNothing);
  });

  testWidgets('synthetic mode is visible only with injected client', (
    tester,
  ) async {
    await tester.pumpWidget(EatLandApp(backend: PublicApiProbe(null)));
    await tester.pumpAndSettle();
    expect(find.text('Backend unavailable'), findsOneWidget);
    expect(find.text('Synthetic test mode'), findsNothing);
    await tester.pumpWidget(const EatLandApp(backend: SyntheticBackend()));
    await tester.pumpAndSettle();
    expect(find.text('Synthetic test mode'), findsOneWidget);
  });
}
