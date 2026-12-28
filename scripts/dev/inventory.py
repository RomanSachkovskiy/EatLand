"""Use the CI graph and inventory rules even when OSV is unavailable."""
import json
from pathlib import Path
import runpy
import sys

graph = Path(sys.argv[1])
audit = runpy.run_path("scripts/ci/audit-dependencies.py")
dependencies = audit["read_graphs"](
    [graph / (name + "-dependencies.json") for name in ("flutter", "dart-sdk")],
    [graph / (name + "-dependencies.json") for name in ("android", "telegram")])
audit["verify_inventory"](Path("docs/third-party/DEPENDENCIES.md"), dependencies)
components = []
for ecosystem, name, version in dependencies:
    component = dict(type="library", name=name, version=version)
    if ecosystem == "Maven":
        component["group"], component["name"] = name.split(":")
    components.append(component)
(graph / "sbom.cdx.json").write_text(json.dumps(dict(
    bomFormat="CycloneDX", specVersion="1.5", version=1, components=components), indent=2) + "\n")
