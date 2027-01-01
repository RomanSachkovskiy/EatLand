import 'package:material_ui/material_ui.dart';

/// Read-only preview records, separate from private recipes and their editions.
/// Only an explicitly approved local release may supply entries.
typedef CatalogEntry = ({String id, String version, String title});

const builtInRecipes = <CatalogEntry>[];

class BuiltInCatalog extends StatelessWidget {
  const BuiltInCatalog(this.openPersonal, {super.key});

  final VoidCallback openPersonal;

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(20),
    children: [
      Semantics(
        header: true,
        child: Text(
          'Встроенный каталог',
          style: Theme.of(context).textTheme.headlineSmall,
        ),
      ),
      const SizedBox(height: 12),
      if (builtInRecipes.isEmpty)
        const Text(
          'В этой версии нет встроенных рецептов. '
          'Создайте свой в разделе «Рецепты». Интернет не нужен.',
        ),
      for (final entry in builtInRecipes)
        ListTile(
          key: ValueKey(entry.id),
          title: Text(entry.title),
          subtitle: Text('Версия ${entry.version}'),
        ),
      FilledButton(
        onPressed: openPersonal,
        child: const Text('К личным рецептам'),
      ),
    ],
  );
}
