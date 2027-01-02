"""Destructive fixtures are forbidden. Require an empty, isolated API 36 AVD."""
import hashlib
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
import tempfile
import zipfile

import build
import release
from release import PACKAGE, require, tool

HERE = Path(__file__).resolve().parent
PROBE = "eatland.probe"


def compile_probe(folder, tools):
    platform = tools.parents[1] / "platforms/android-36/android.jar"
    manifest = folder / "AndroidManifest.xml"
    manifest.write_text(
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android" '
        'package="eatland.probe" android:versionCode="1">'
        '<uses-sdk android:minSdkVersion="24" android:targetSdkVersion="36"/>'
        '<application android:allowBackup="false"/>'
        '<instrumentation android:name="eatland.probe.UpgradeProbe" '
        'android:targetPackage="eatland.client"/></manifest>', encoding="utf-8")
    print("UPGRADE probe-javac", flush=True)
    tool(["javac", "-source", "8", "-target", "8", "-bootclasspath", platform,
          "-d", folder, HERE / "UpgradeProbe.java"])
    print("UPGRADE probe-d8", flush=True)
    tool([tools / "d8", "--min-api", "24", "--lib", platform, "--output", folder,
          folder / "eatland/probe/UpgradeProbe.class"])
    plain = folder / "probe-raw.apk"
    print("UPGRADE probe-link", flush=True)
    tool([tools / "aapt2", "link", "-I", platform, "--manifest", manifest, "-o", plain])
    with zipfile.ZipFile(plain, "a") as apk:
        apk.write(folder / "classes.dex", "classes.dex")
    print("UPGRADE probe-align", flush=True)
    tool([tools / "zipalign", "4", plain, folder / "probe.apk"])


def test_sign(folder, tools):
    # No Gradle invocation or project build after creating this disposable key.
    password = secrets.token_hex(32).encode()
    store = folder / "temporary.p12"
    tool(["keytool", "-genkeypair", "-keystore", store, "-storetype", "PKCS12",
          "-alias", release.ALIAS, "-keyalg", "RSA", "-keysize", "3072",
          "-validity", "2", "-dname", "CN=Disposable EatLand update test"],
         (password + b"\n") * 3)
    der = tool(["keytool", "-exportcert", "-keystore", store, "-storetype", "PKCS12",
                "-alias", release.ALIAS], password + b"\n")
    require(len(der) > 256)
    pin = hashlib.sha256(der).hexdigest()
    for name in ("probe", "base", "candidate"):
        dst = folder / (name + "-test.apk")
        # The two-day key is generated here only. No production policy switch.
        tool([tools / "apksigner", "sign", "--ks", store, "--ks-type", "PKCS12",
              "--ks-key-alias", release.ALIAS, "--ks-pass", "stdin", "--key-pass", "stdin",
              "--v2-signing-enabled", "true", "--v4-signing-enabled", "false",
              "--out", dst, folder / (name + ".apk")], (password + b"\n") * 2)
        release.verify(dst, pin, tools)
        if name != "probe":
            release.inspect(dst, 2 if name == "base" else 3, tools, unsigned=False)
    # The actual verifier must reject an independent, wrong pin.
    wrong = ("0" if pin[0] != "0" else "1") + pin[1:]
    try:
        release.verify(folder / "candidate-test.apk", wrong, tools)
    except ValueError:
        pass
    else:
        raise AssertionError("certificate mismatch accepted")
    store.unlink()
    return pin, {name: release.digest(folder / (name + "-test.apk"))
                 for name in ("probe", "base", "candidate")}


def check_device(shell, present=(), session=None):
    require(shell("getprop", "sys.boot_completed") == "1")
    require(shell("getprop", "ro.kernel.qemu") == "1" or
            shell("getprop", "ro.boot.qemu") == "1")
    require(shell("getprop", "ro.build.version.sdk") == "36")
    require(shell("getprop", "ro.product.cpu.abi") == "x86_64")
    require(shell("settings", "get", "global", "airplane_mode_on") == "1")
    require(shell("settings", "get", "global", "wifi_on") == "0")
    require(shell("am", "get-current-user") == "0")
    users = shell("pm", "list", "users")
    require(re.fullmatch(r"Users:\s+UserInfo\{0:[^{}\r\n]*:[0-9a-fA-F]+\} running", users))
    packages = shell("pm", "list", "packages", "-u").splitlines()
    require("package:android" in packages)
    require(all(re.fullmatch(r"package:[a-zA-Z0-9_.]+", p) for p in packages))
    for package in (PACKAGE, PROBE):
        require(packages.count("package:" + package) == int(package in present))
    require(re.fullmatch(r"Physical size: (?:\d+x\d+\r?\nOverride size: )?1080x1920",
                         shell("wm", "size")))
    boot = shell("settings", "get", "global", "boot_count")
    require(re.fullmatch(r"[0-9]+", boot))
    day = shell("date", "+%F")
    require(re.fullmatch(r"\d{4}-\d{2}-\d{2}", day))
    require(session is None or session == (boot, day))
    return boot, day


def installed(shell, package, sha):
    # Reject split APKs, an empty reply, extra diagnostics and unsafe shell paths.
    path = shell("pm", "path", package)
    match = re.fullmatch(r"package:(/data/app/(?:[A-Za-z0-9_~=+.-]+/)+base\.apk)", path)
    require(match and not {".", ".."}.intersection(match[1].split("/")))
    require(Path(match[1]).parent.name.startswith(package + "-"))
    require(re.fullmatch(r"[0-9a-f]{64}", sha))
    require(shell("sha256sum", match[1]).split() == [sha, match[1]])


def inputs(folder, hashes, pin):
    tools = build.tools()
    for name in ("base", "candidate", "probe"):
        path = folder / (name + "-test.apk")
        require(path.is_file() and not path.is_symlink() and release.digest(path) == hashes[name])
        release.verify(path, pin, tools)
        if name != "probe":
            release.inspect(path, 2 if name == "base" else 3, tools, unsigned=False)
        else:
            info = tool([tools / "aapt2", "dump", "badging", path]).decode()
            require(re.findall(r"^package: name='([^']+)'", info, re.M) == [PROBE])
    require(len(set(hashes.values())) == 3)


def snapshot(shell):
    shell("am", "force-stop", PACKAGE)
    result = shell("am", "instrument", "-w", PROBE + "/.UpgradeProbe")
    require(re.findall(r"^INSTRUMENTATION_CODE: (.*)$", result, re.M) == ["-1"])
    require("INSTRUMENTATION_FAILED" not in result and "shortMsg=" not in result)
    scope, = re.findall(r"^INSTRUMENTATION_RESULT: scope=([a-f0-9]{64})$", result, re.M)
    data, = re.findall(r"^INSTRUMENTATION_RESULT: snapshot=([a-f0-9]{64})$", result, re.M)
    shell("am", "force-stop", PACKAGE)
    return scope, data


def version(shell, expected):
    info = shell("dumpsys", "package", PACKAGE)
    require(set(re.findall(r"\bversionCode=(\d+)", info)) == {str(expected)})
    uid, = re.findall(r"^package:eatland\.client uid:(\d+)$",
                      shell("pm", "list", "packages", "-U", PACKAGE), re.M)
    require(10000 <= int(uid) <= 19999)
    return uid


def seed(ui):
    ui["wait_ready"](ui["shell"])
    ui["launch"]()
    tap, enter, see = ui["tap"], ui["enter"], ui["bounds"]
    tap("Продолжить как гость")
    ui["edit"](3)
    tap("Разделы")
    tap("Рецепты")
    tap("Создать рецепт")
    enter("Название *", "Oats")
    tap("Добавить ингредиент")
    tap("Выбрать продукт *")
    tap("Создать продукт")
    enter("Название *", "Grain")
    tap("Сохранить")
    enter("Количество *", "20")
    tap("Сохранить")
    enter("Шаг 1", "Mix")
    tap("Сохранить")
    tap("В избранное")
    see("Из избранного")
    ui["launch"]()
    tap("Разделы")
    tap("Холодильник")
    tap("Добавить партию")
    tap("Выбрать продукт *")
    tap("Grain")
    enter("Количество *", "30")
    enter("Годен до", "2098-12-31")
    tap("Сохранить")
    see("30 г")
    ui["launch"]()
    tap("Разделы")
    tap("План питания")
    for _ in range(2):
        tap("Добавить блюдо", scroll=True)
        tap("Oats")
        tap("Сохранить в плане")
    ui["launch"]()
    tap("Разделы")
    tap("Покупки")
    tap("Внести покупку", scroll=True)
    enter("Куплено, г", "10")
    enter("Годен до", "2099-12-31")
    tap("Проверить покупку")
    tap("Подтвердить покупку")
    see("Покупки не нужны", scroll=True)
    ui["launch"]()
    tap("Разделы")
    tap("План питания")
    tap("Готовить", scroll=True)
    tap("Подтвердить списание", scroll=True)
    see("Приготовлено", scroll=True)


def verify_ui(ui):
    tap, see = ui["tap"], ui["bounds"]

    def visit(section):
        ui["launch"]()  # force-stop before every independent observation
        see("Участники: 3")
        tap("Разделы")
        tap(section)

    visit("Рецепты")
    tap("Избранное")
    tap("Oats", scroll=True)
    see("Из избранного", scroll=True)
    for year, initial in ((2098, 30), (2099, 10)):
        visit("Холодильник")
        tap(f"Актуален {year}-12-31", scroll=True)
        see(f"Годен до: {year}-12-31")
        if year == 2099:
            see("Источник: Покупки", scroll=True)
        see("10 г", scroll=True)
        see(f"Изначально: {initial} г", scroll=True)
    visit("План питания")
    see("Приготовлено", scroll=True)
    visit("План питания")
    see("Готовить", scroll=True)
    visit("Покупки")
    see("Покупки не нужны", scroll=True)


def exercise(ui, folder, hashes, pin, session):
    shell, adb = ui["shell"], ui["adb"]
    check_device(shell, (), session)
    inputs(folder, hashes, pin)

    def install(name, present, flags=()):
        check_device(shell, present, session)
        path = folder / (name + "-test.apk")
        require(not path.is_symlink() and release.digest(path) == hashes[name])
        require("Success" in adb("install", *flags, path).splitlines())
        installed(shell, PROBE if name == "probe" else PACKAGE, hashes[name])

    shell("input", "keyevent", "KEYCODE_WAKEUP")
    shell("wm", "dismiss-keyguard")
    print("UPGRADE install-base", flush=True)
    install("base", ())
    uid = version(shell, 2)
    print("UPGRADE install-probe", flush=True)
    install("probe", (PACKAGE,))
    both = (PACKAGE, PROBE)
    check_device(shell, both, session)
    try:
        print("UPGRADE seed", flush=True)
        seed(ui)
        verify_ui(ui)
        check_device(shell, both, session)
        installed(shell, PACKAGE, hashes["base"])
        installed(shell, PROBE, hashes["probe"])
        require(uid == version(shell, 2))
        print("UPGRADE snapshot", flush=True)
        before = snapshot(shell)
        print("UPGRADE install-replace", flush=True)
        install("candidate", both, ("-r",))
        check_device(shell, both, session)
        require(uid == version(shell, 3))
        installed(shell, PROBE, hashes["probe"])
        print("UPGRADE compare", flush=True)
        require(snapshot(shell) == before)
        print("UPGRADE reopen", flush=True)
        for _ in range(2):
            verify_ui(ui)
            check_device(shell, both, session)
            installed(shell, PACKAGE, hashes["candidate"])
            require(version(shell, 3) == uid and snapshot(shell)[0] == before[0])
    finally:
        shell("rm", "-f", "/data/local/tmp/eatland-storage.xml")


def transport(listing):
    rows = listing.splitlines()
    require(len(rows) == 2 and rows[0] == "List of devices attached")
    match = re.fullmatch(r"emulator-5554\s+device\s+.*\btransport_id:([1-9]\d*)", rows[1])
    require(match)
    return match[1]


def bind_ui(ui):
    # Pin all commands including the imported UI helpers to this transport.
    # A replacement emulator at the same port must not receive the next install.
    binary = ui["ADB"]
    listing = subprocess.check_output([binary, "devices", "-l"], text=True, timeout=30)
    target = transport(listing.strip())

    def adb(*args):
        timeout = 180 if args[0] == "install" or args[:2] == ("shell", "am") else 30
        return subprocess.check_output(
            [binary, "-t", target, *map(str, args)], timeout=timeout, text=True
        ).strip()

    ui["adb"] = adb
    ui["shell"].__globals__["adb"] = adb
    wait_ready = runpy.run_path(str(HERE.parent / "ci/android-ui.py"))["wait_ready"]
    launch = ui["launch"]

    def focused_launch():
        launch()
        wait_ready(ui["shell"], home=False)

    ui["wait_ready"] = wait_ready
    ui["launch"] = focused_launch


def main():
    build.isolated()
    require(len(sys.argv) == 3 and sys.argv[2] == "--disposable-emulator-5554")
    tree = sys.argv[1]
    require(build.git("rev-parse", build.BASE + "^{tree}").decode().strip() == build.BASE_TREE)
    require(tree != build.BASE_TREE)
    os.umask(0o077)
    ui = runpy.run_path(str(HERE.parent / "ci/storage-ui.py"))
    print("UPGRADE adb-bind", flush=True)
    bind_ui(ui)
    print("UPGRADE adb-preflight", flush=True)
    session = check_device(ui["shell"])
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work).resolve()
        print("UPGRADE base", flush=True)
        build.build(build.BASE_TREE, 2, folder / "base.apk")
        print("UPGRADE candidate", flush=True)
        build.build(tree, 3, folder / "candidate.apk")
        compile_probe(folder, build.tools())
        print("UPGRADE test-sign", flush=True)
        pin, hashes = test_sign(folder, build.tools())
        for name in ("base", "candidate"):
            print(name, hashes[name])
        print("UPGRADE adb-exercise", flush=True)
        exercise(ui, folder, hashes, pin, session)
        print("PASS", build.BASE, build.BASE_TREE, tree, PACKAGE, "2 -> 3", pin)


if __name__ == "__main__":
    main()
