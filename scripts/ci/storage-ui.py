"""Exercise the actual Flutter form on the isolated offline AVD. Never export UI dumps."""
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from xml.etree import ElementTree

ADB = Path(os.environ["ANDROID_HOME"]) / "platform-tools/adb"
PACKAGE = "eatland.client"


def adb(*args):
    return subprocess.check_output(
        [ADB, "-s", "emulator-5554", *map(str, args)], timeout=25
    ).decode("utf-8").strip()


def shell(*args):
    return adb("shell", *args)


def bounds(label, *, scroll=False, field=False):
    for attempt in range(16):
        path = "/data/local/tmp/eatland-storage.xml"
        try:
            shell("rm", "-f", path)
            shell("uiautomator", "dump", path)
            root = ElementTree.fromstring(adb("exec-out", "cat", path))
        except (ElementTree.ParseError, subprocess.SubprocessError):
            time.sleep(1)
            continue
        for node in root.iter("node"):
            if node.get("package") != PACKAGE:
                continue
            labels = node.get("text", "") + "\n" + node.get("content-desc", "")
            if field:
                if node.get("class") != "android.widget.EditText":
                    continue
            elif label not in labels.splitlines():
                continue
            x, y, right, bottom = map(int, re.findall(r"\d+", node.get("bounds")))
            if right > x and bottom > y:
                return (x + right) // 2, (y + bottom) // 2
        if scroll:
            shell("input", "swipe", 500, 1430, 500, 380, 420)
        else:
            time.sleep(1)
    raise RuntimeError(f"Expected synthetic UI state missing: {label}")


def tap(label, **options):
    shell("input", "tap", *bounds(label, **options))
    time.sleep(1)


def launch():
    shell("am", "force-stop", PACKAGE)
    shell("am", "start", "-W", "-n", PACKAGE + "/.MainActivity")


def edit(count, *, replace=False):
    tap("Изменить профиль" if replace else "Создать профиль")
    tap("Количество участников", field=True)
    if replace:
        shell("input", "keyevent", "KEYCODE_MOVE_END", "KEYCODE_DEL")
    shell("input", "text", str(count))
    if "mInputShown=true" in shell("dumpsys", "input_method"):
        shell("input", "keyevent", "KEYCODE_BACK")
    tap("Сохранить", scroll=True)
    bounds(f"Участники: {count}")
    launch()
    bounds(f"Участники: {count}")
    print("Offline profile round trip after force-stop passed", flush=True)


def scope():
    value = shell("run-as", PACKAGE, "ls", "no_backup/guest")
    if not re.fullmatch(r"[a-f0-9-]{36}", value):
        raise RuntimeError("Expected one guest namespace")
    return value


if __name__ == "__main__":
    if sys.argv[1:] == ["--guest-only"]:
        tap("Продолжить как гость")
        bounds("Создать профиль")
        scope()
        print("Encrypted guest opened on the distributed APK")
        sys.exit(0)
    shell("input", "keyevent", "KEYCODE_WAKEUP")
    shell("wm", "dismiss-keyguard")
    shell("wm", "size", "1080x1920")
    shell("svc", "power", "stayon", "true")
    launch()
    tap("Продолжить как гость")
    bounds("Создать профиль")
    original = scope()
    edit(2)
    edit(3, replace=True)
    if scope() != original:
        raise RuntimeError("Guest changed on reopen")
    tap("Удалить локальные данные", scroll=True)
    tap("Отмена")
    launch()
    bounds("Участники: 3")
    tap("Удалить локальные данные", scroll=True)
    tap("Удалить навсегда")
    launch()
    bounds("Продолжить как гость")
    if shell("run-as", PACKAGE, "ls", "no_backup/guest"):
        raise RuntimeError("Profile files survived reset")
    tap("Продолжить как гость")
    bounds("Создать профиль")
    if scope() == original:
        raise RuntimeError("Guest reused after reset")
    print("Profile edit, reset cancellation, confirmed reset and guest rotation passed")
