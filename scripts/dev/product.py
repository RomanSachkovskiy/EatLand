import os
from pathlib import Path
import sys
import zipfile

from tools import CACHE
from products import package, verify_product, read_web_index

kind, directory = sys.argv[1:]
root = Path(directory)
engine = read_web_index(CACHE / "web.json") if kind == "web" else None
source = dict(tree=os.environ["TREE"], producer="local-preflight", kind=kind)
package(kind, root, engine, provenance=source)
verify_product(kind, root, source, engine)
with zipfile.ZipFile(Path(os.environ["OUT"]) / kind / (kind + ".zip"), "x", zipfile.ZIP_DEFLATED) as z:
    for file in sorted(root.rglob("*")):
        if file.is_file():
            z.write(file, file.relative_to(root))
