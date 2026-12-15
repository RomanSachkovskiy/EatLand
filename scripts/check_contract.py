#!/usr/bin/env python3
"""Verify the independently approved EatLand contract transfer."""

import argparse
import hashlib
import json
import stat
from pathlib import Path
import re
import shutil
import sys
import tempfile
from urllib.parse import urlsplit
import zipfile

APPROVED = {
    "openapi.json": "8939c446e7f242fa866eb316cd5212970f828cc387b765c0eec4f95ee0e51327",
    "manifest.json": "c42777e1656356a5d2e8bacf6da3d7b1aa18f2698feb8c53fcfdaeca1c9945f9",
    "README.md": "0b647de3f6d85beb4647b5f291e2f8bbed3cc9e82678ecfd8fbe8cc6828578bc",
    "auth-providers.json": "fc9b56075ffc692703d01cf1980e969e932f4fc6c230b5dcdef1481cdf482649",
    "planning-job.json": "7ce23dba33e1a173cd98af9f8780eb37e66dadfa8f4134baef640167eb48ea1a",
}
ARCHIVE_SHA256 = "1d07d30e5e690333d006d5011fd14898c8dcf22ac0252e176ec7999f808bf33a"
GENERATOR = {
    "version": "7.28.0",
    "sha256": "5790e99b92fb0d3c423aebe524222fbb7b835e7088bafcc4f241f93f73845b00",
}
MAX_TRANSFER_BYTES = 8 * 1024 * 1024
PATHS = {
    "/api/v1/auth/providers",
    "/api/v1/me",
    "/api/v1/products/eatland/planning-jobs/{id}",
}
PRIVATE_NAME = re.compile(r"admin|internal|password|credential|secret|postgres|flyway", re.I)
URL = re.compile(r'\b(?:https?|postgres(?:ql)?|jdbc)://[^\s<>"\x27]+', re.I)
# Absolute URLs need explicit review against the approved bytes before import.
PUBLIC_URL_HOSTS = {"github.com", "spec.openapis.org", "www.rfc-editor.org", "www.iana.org"}


def demand(condition, message):
    if not condition:
        raise ValueError(message)


def object_pairs(pairs):
    result = {}
    for key, value in pairs:
        demand(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def invalid_constant(_):
    raise ValueError("nonfinite JSON value")


def strict_json(data):
    parsed = json.loads(data.decode("utf-8"), object_pairs_hook=object_pairs,
                        parse_constant=invalid_constant)
    demand(isinstance(parsed, dict), "expected JSON object")
    return parsed


def public_text(value):
    for match in URL.finditer(value):
        uri = urlsplit(match.group())
        demand(uri.scheme == "https" and uri.hostname in PUBLIC_URL_HOSTS and
               uri.username is None and uri.password is None and uri.port is None and not uri.query,
               "unapproved URL in transfer")


def inspect_schema(document):
    demand(document.get("openapi") == "3.0.3", "OpenAPI version mismatch")
    demand(document.get("info", {}).get("version") == "1.0.0", "contract version mismatch")
    demand(set(document.get("paths", {})) == PATHS, "unexpected public path")
    components = document.get("components", {})
    demand(set(components) <= {"schemas", "responses", "parameters", "headers", "securitySchemes"},
           "unapproved component group")
    schemes = components.get("securitySchemes", {})
    demand(len(schemes) <= 1, "unexpected security schemes")
    for scheme in schemes.values():
        demand(scheme.get("type") == "http" and scheme.get("scheme") == "bearer",
               "unapproved security scheme")
    seen = set()

    def resolve(ref):
        demand(re.fullmatch(r"#/components/(schemas|responses|parameters|headers)/[A-Za-z0-9._-]+", ref),
               "unapproved reference")
        _, _, group, name = ref.split("/")
        demand(name in components.get(group, {}), "unresolved local reference")
        return components[group][name]

    def visit(value):
        if isinstance(value, dict):
            for key, item in value.items():
                public_text(key)
                if key == "$ref":
                    target = resolve(item)
                    if item not in seen:
                        seen.add(item)
                        visit(target)
                elif key == "security":
                    demand(isinstance(item, list) and all(
                        isinstance(requirement, dict) and set(requirement) <= set(schemes)
                        and all(scopes == [] for scopes in requirement.values())
                        for requirement in item), "unknown security requirement")
                    for requirement in item:
                        seen.update(f"#/components/securitySchemes/{name}" for name in requirement)
                else:
                    demand(not key.lower().startswith("x-"), "unreviewed OpenAPI extension")
                    visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, str):
            public_text(value)

    for path, item in document["paths"].items():
        demand(set(item) <= {"get", "parameters", "summary", "description"} and "get" in item,
               "unexpected HTTP method or path metadata")
        op = item["get"]
        demand(isinstance(op.get("responses"), dict) and op["responses"], "operation responses missing")
        demand(not ({"callbacks", "requestBody", "servers"} & set(op)), "unexpected GET configuration")
        seen_parameters = set()
        for parameter in [*item.get("parameters", []), *op.get("parameters", [])]:
            if "$ref" in parameter:
                parameter = resolve(parameter["$ref"])
            pair = (parameter.get("in"), parameter.get("name"))
            demand(pair not in seen_parameters, "duplicate operation parameter")
            seen_parameters.add(pair)
            allowed = (path.endswith("/{id}") and pair == ("path", "id")
                       and parameter.get("required") is True
                       and parameter.get("schema") == {"type": "string", "format": "uuid"})
            demand(allowed, "unapproved operation parameter")
        demand(not path.endswith("/{id}") or ("path", "id") in seen_parameters,
               "planning job id is missing")
    visit({key: value for key, value in document.items() if key != "components"})
    for group, definitions in components.items():
        for name, definition in definitions.items():
            demand(not PRIVATE_NAME.search(name), "closed component name")
            demand(f"#/components/{group}/{name}" in seen, "unreachable component")
            visit(definition)


def verify(directory, approved=APPROVED):
    demand(directory.is_dir() and not directory.is_symlink(),
           "approved five-file contract package is missing")
    children = list(directory.iterdir())
    demand({child.name for child in children} == set(approved)
           and all(child.is_file() and not child.is_symlink() for child in children),
           "transfer must contain exactly five ordinary files")
    files = {}
    for child in children:
        demand(child.stat().st_size <= MAX_TRANSFER_BYTES, f"oversized file: {child.name}")
        files[child.name] = child.read_bytes()
    return verify_files(files, approved)


def verify_files(files, approved=APPROVED):
    demand(set(files) == set(approved), "unexpected transfer file set")
    for name, digest in approved.items():
        data = files[name]
        demand(hashlib.sha256(data).hexdigest() == digest, f"unapproved SHA-256: {name}")
        public_text(data.decode("utf-8"))
        if name.endswith(".json"):
            strict_json(data)
    manifest = strict_json(files["manifest.json"])
    demand(manifest == {
        "contractVersion": "1.0.0",
        "generator": GENERATOR,
        "files": {name: digest for name, digest in approved.items() if name != "manifest.json"},
    }, "manifest metadata does not match the approved contract and generator")
    document = strict_json(files["openapi.json"])
    inspect_schema(document)
    if approved == APPROVED:
        components = document["components"]
        demand(set(components) == {"schemas", "responses", "securitySchemes"}
               and set(components["schemas"]) == {
                   "AuthProvider", "AuthProviders", "CurrentAccount", "PlanningJobStatus", "Problem",
               }
               and set(components["responses"]) == {"Problem"}
               and components["securitySchemes"] == {
                   "moonSession": {"scheme": "bearer", "type": "http"},
               }, "approved public component set mismatch")
        job = document["paths"]["/api/v1/products/eatland/planning-jobs/{id}"]["get"]
        demand(job["responses"]["200"]["headers"]["ETag"]["schema"] == {"type": "string"},
               "planning ETag must be an opaque string")
    return files


def verify_archive(path):
    demand(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_TRANSFER_BYTES,
           "expected an ordinary, bounded transfer ZIP")
    with path.open("rb") as stream:
        demand(hashlib.file_digest(stream, "sha256").hexdigest() == ARCHIVE_SHA256,
               "unapproved transfer archive SHA-256")
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            members = archive.infolist()
            demand(len(members) == len(APPROVED)
                   and {member.filename for member in members} == set(APPROVED),
                   "ZIP must contain the five approved top-level names exactly once")
            for member in members:
                mode = stat.S_IFMT(member.external_attr >> 16)
                demand(mode in (0, stat.S_IFREG) and not member.is_dir()
                       and not member.flag_bits & 1 and member.file_size <= MAX_TRANSFER_BYTES,
                       "ZIP member is not an ordinary, bounded file")
            return verify_files({member.filename: archive.read(member) for member in members})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--archive", action="store_true", help="verify the approved ZIP")
    parser.add_argument("--import-to", type=Path)
    args = parser.parse_args()
    try:
        files = verify_archive(args.source) if args.archive else verify(args.source)
        if args.import_to:
            target = args.import_to
            demand(not target.exists() and not target.is_symlink(), "import destination already exists")
            temporary = Path(tempfile.mkdtemp(prefix=".contract-", dir=target.parent))
            try:
                for name, data in files.items():
                    (temporary / name).write_bytes(data)
                temporary.rename(target)
            finally:
                if temporary.exists():
                    shutil.rmtree(temporary)
        print("Approved EatLand contract 1.0.0 checks passed")
    except (ValueError, KeyError, TypeError, AttributeError, OSError, zipfile.BadZipFile) as exc:
        print(f"Contract verification failed: {exc if isinstance(exc, ValueError) else type(exc).__name__}",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
