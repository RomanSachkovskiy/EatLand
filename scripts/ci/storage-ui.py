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
                # Some API levels omit the hint. The synthetic flow fills the
                # first still-empty field in visual order on each form.
                description = (labels + node.get("hint", "")).strip()
                if label != "Количество участников" and description and label not in description:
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


def enter(label, text):
    tap(label, field=True, scroll=True)
    shell("input", "text", text)
    if "mInputShown=true" in shell("dumpsys", "input_method"):
        shell("input", "keyevent", "KEYCODE_BACK")


def kitchen_nodes():
    path = "/data/local/tmp/eatland-storage.xml"
    shell("rm", "-f", path)
    shell("uiautomator", "dump", path)
    root = ElementTree.fromstring(adb("exec-out", "cat", path))
    nodes = []
    for node in root.iter("node"):
        if node.get("package") != PACKAGE or node.get("visible-to-user") == "false":
            continue
        rect = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
        if not rect:
            continue
        x, y, right, bottom = map(int, rect.groups())
        if x < right and y < bottom:
            lines = (node.get("text", "") + "\n" + node.get("content-desc", "")).splitlines()
            nodes.append((set(lines), ((x + right) // 2, (y + bottom) // 2),
                          node.get("enabled") != "false"))
    return nodes


def kitchen_wait(stage, label, *, alongside=None, summary=None, scroll=0, press=False):
    # Only observations and swipes may repeat. Never retry a tap, even on ADB timeout.
    state = "no-app"
    for attempt in range(16):
        try:
            nodes = kitchen_nodes()
        except (ElementTree.ParseError, subprocess.SubprocessError):
            state = "dump-failed"
            time.sleep(1)
            continue
        visible = set().union(*(lines for lines, _, _ in nodes))
        if "Повторить чтение" in visible:
            state = "read-error"
            break
        if not nodes or "Обновляем план…" in visible:
            state = "loading" if nodes else "no-app"
            time.sleep(1)
            continue
        for lines, point, enabled in nodes:
            if label not in lines or (alongside and alongside not in visible):
                continue
            if summary and summary not in lines:
                continue
            if press:
                if not enabled:
                    continue
                shell("input", "tap", *point)
                time.sleep(1)
            print("Kitchen", stage, "ok", flush=True)
            return
        state = next((code for text, code in (
            ("Нет запланированных блюд", "empty-plan"),
            ("Покупки не нужны", "no-deficit"),
            ("Внести покупку", "unexpected-offer"),
            ("Сохранить в плане", "draft"),
            ("На этот день блюд пока нет", "empty-day"),
            ("Всё есть", "covered"),
            ("Только текущий день", "shopping"),
            ("Добавить блюдо", "plan"),
        ) if text in visible), "not-visible")
        # A rebuilt ListView can restore its offset. Search both directions with overlap.
        if scroll and attempt < 15 and state != "draft":
            start, end = (1350, 780) if scroll > 0 else (780, 1350)
            shell("input", "swipe", 500, start, 500, end, 450)
            if (attempt + 1) % 5 == 0:
                scroll = -scroll
        time.sleep(1)
    raise RuntimeError(f"Kitchen {stage} failed ({state})")


def plan_and_buy():
    launch()
    bounds("Участники: 3")
    day = shell("date", "+%F")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise RuntimeError("Kitchen invalid device date")
    tap("Разделы")
    tap("План питания")
    kitchen_wait("plan-open", day, alongside="Сегодня")
    # Schedule.run replaces the list while write + load are pending. With 30 g
    # in stock the first 20 g dish is covered, only the second can be short.
    for index, status in enumerate(("Всё есть", "Не хватает: 1"), 1):
        kitchen_wait(f"add-{index}", "Добавить блюдо", scroll=1 if index == 1 else -1, press=True)
        kitchen_wait(f"choose-{index}", "Oats", alongside="Выберите рецепт", press=True)
        kitchen_wait(f"save-{index}", "Сохранить в плане", alongside=day, press=True)
        kitchen_wait(f"saved-{index}", status, alongside="Завтрак · Oats", scroll=1)
    launch()
    bounds("Участники: 3")
    if shell("date", "+%F") != day:
        raise RuntimeError("Kitchen date changed across restart")
    tap("Разделы")
    tap("Покупки")
    kitchen_wait("shopping-open", "Дни готовки: " + day, scroll=1)
    kitchen_wait("offer", "Внести покупку", scroll=1, press=True,
                 summary="Grain · нужно 40 г, есть 30 г, не хватает 10 г")
    enter("Куплено, г", "10")
    enter("Годен до", "2099-12-31")
    tap("Проверить покупку")
    tap("Подтвердить покупку")
    kitchen_wait("purchased", "Покупки не нужны", scroll=-1)


def kitchen():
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
    bounds("Из избранного")
    launch()
    tap("Разделы")
    tap("Холодильник")
    tap("Добавить партию")
    tap("Выбрать продукт *")
    tap("Grain")
    enter("Количество *", "30")
    enter("Годен до", "2099-12-31")
    tap("Сохранить")
    bounds("30 г")
    launch()
    tap("Разделы")
    tap("Рецепты")
    tap("Избранное")
    tap("Oats", scroll=True)
    bounds("Всё есть", scroll=True)
    plan_and_buy()
    launch()
    tap("Разделы")
    tap("План питания")
    tap("Готовить", scroll=True)
    tap("Отмена")
    tap("Готовить", scroll=True)
    tap("Подтвердить списание", scroll=True)
    bounds("Приготовлено", scroll=True)
    launch()
    tap("Разделы")
    tap("План питания")
    bounds("Приготовлено", scroll=True)
    print("O1.3 plan, shopping and cooking survived force-stop", flush=True)
    launch()
    bounds("Участники: 3")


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
    if sys.argv[1:] != ["--existing"]:
        tap("Продолжить как гость")
    bounds("Создать профиль")
    original = scope()
    edit(2)
    edit(3, replace=True)
    kitchen()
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
