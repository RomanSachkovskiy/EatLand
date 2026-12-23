import 'package:flutter/foundation.dart'
    show TargetPlatform, defaultTargetPlatform, kIsWeb;
import 'package:material_ui/material_ui.dart';

import 'offline/channel.dart';
import 'offline/home.dart';
import 'offline/repository.dart';
import 'public_api.dart';

const _apiOrigin = String.fromEnvironment('EATLAND_API_ORIGIN');

class SyntheticBackend implements BackendProbe {
  const SyntheticBackend();

  @override
  Future<BackendState> check() async => BackendState.synthetic;
}

void main() {
  final backend = PublicApiProbe(publicOrigin(_apiOrigin));
  if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
    runApp(
      OfflineApp(
        repository: LocalRepository(AndroidDatabase()),
        backend: backend,
      ),
    );
  } else {
    runApp(EatLandApp(backend: backend));
  }
}

class EatLandApp extends StatelessWidget {
  const EatLandApp({super.key, required this.backend});

  final BackendProbe backend;

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'EatLand',
    theme: ThemeData(colorSchemeSeed: Colors.green),
    home: _Home(backend: backend),
  );
}

class _Home extends StatefulWidget {
  const _Home({required this.backend});

  final BackendProbe backend;

  @override
  State<_Home> createState() => _HomeState();
}

class _HomeState extends State<_Home> {
  late Future<BackendState> _status = _probe();
  int _destination = 0;

  Future<BackendState> _probe() async {
    try {
      return await widget.backend.check().timeout(const Duration(seconds: 5));
    } on Exception {
      return BackendState.error;
    }
  }

  @override
  void didUpdateWidget(covariant _Home oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.backend != widget.backend) {
      _status = _probe();
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('EatLand')),
    body: Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 480),
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: _destination == 1
              ? const Text('Android and Web client infrastructure.')
              : FutureBuilder<BackendState>(
                  future: _status,
                  builder: (context, snapshot) {
                    if (snapshot.connectionState != ConnectionState.done) {
                      return const CircularProgressIndicator(
                        semanticsLabel: 'Checking backend',
                      );
                    }
                    final message = switch (snapshot.data) {
                      BackendState.synthetic => 'Synthetic test mode',
                      BackendState.available => 'Backend available',
                      BackendState.unavailable => 'Backend unavailable',
                      _ => 'Unable to connect to the backend',
                    };
                    return Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(message),
                        if (snapshot.data != BackendState.synthetic &&
                            snapshot.data != BackendState.available)
                          TextButton(
                            onPressed: () => setState(() => _status = _probe()),
                            child: const Text('Retry'),
                          ),
                      ],
                    );
                  },
                ),
        ),
      ),
    ),
    bottomNavigationBar: NavigationBar(
      selectedIndex: _destination,
      onDestinationSelected: (index) => setState(() => _destination = index),
      destinations: const [
        NavigationDestination(icon: Icon(Icons.home_outlined), label: 'Home'),
        NavigationDestination(icon: Icon(Icons.info_outline), label: 'About'),
      ],
    ),
  );
}
