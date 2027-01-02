"""Synthetic UI frames only. Never invoke ADB or an Android SDK."""
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import call, patch

spec = importlib.util.spec_from_file_location(
    "storage_ui", Path(__file__).resolve().parents[1] / "ci/storage-ui.py")
ui = importlib.util.module_from_spec(spec)
with patch.dict(os.environ, ANDROID_HOME="/unused"):
    spec.loader.exec_module(ui)

DAY = "2026-03-06"
OFFER = "Grain · нужно 40 г, есть 30 г, не хватает 10 г"


def frame(*lines, y=100):
    return [(set(lines), (500, y), True)]


def plan():
    return [
        frame("Сегодня", DAY), frame("Добавить блюдо", y=101),
        frame("Выберите рецепт", "Oats", y=102), frame("Сохранить в плане", DAY, y=103),
        frame("Обновляем план…"), frame("Завтрак · Oats", "Всё есть"),
        frame("Всё есть"), frame("Добавить блюдо", y=104),
        frame("Выберите рецепт", "Oats", y=105), frame("Сохранить в плане", DAY, y=106),
    ]


class StorageKitchenTests(unittest.TestCase):
    def setUp(self):
        for name in ("tap", "enter", "bounds", "shell", "launch", "kitchen_nodes"):
            self.patch_attr(ui, name)
        self.patch_attr(ui.time, "sleep")
        ui.shell.return_value = DAY

    def patch_attr(self, obj, name):
        replacement = patch.object(obj, name)
        replacement.start()
        self.addCleanup(replacement.stop)

    def taps(self):
        return [c.args[-1] for c in ui.shell.call_args_list if c.args[:2] == ("input", "tap")]

    def test_slow_reload_and_lazy_cards_before_restart(self):
        frames = plan() + [
            frame("Сохранить в плане", DAY), frame("Обновляем план…"),
            frame("Завтрак · Oats", "Всё есть"), frame("Завтрак · Oats", "Не хватает: 1"),
            frame("Обновляем план…"), frame("Дни готовки: " + DAY), frame("Купить минимум: 10 г"),
            frame("Внести покупку", OFFER, y=107), frame("Обновляем план…"), frame("Покупки не нужны"),
        ]
        ui.kitchen_nodes.side_effect = frames
        restarts = []
        ui.launch.side_effect = lambda: restarts.append(ui.kitchen_nodes.call_count)
        ui.plan_and_buy()
        self.assertEqual(restarts, [0, 14])
        self.assertEqual(self.taps(), list(range(101, 108)))
        self.assertEqual(ui.tap.call_args_list, [
            call("Разделы"), call("План питания"), call("Разделы"), call("Покупки"),
            call("Проверить покупку"), call("Подтвердить покупку")])
        self.assertEqual(ui.enter.call_args_list, [call("Куплено, г", "10"), call("Годен до", "2099-12-31")])
        for start, end in ((780, 1350), (1350, 780)):
            ui.shell.assert_any_call("input", "swipe", 500, start, 500, end, 450)

    def test_no_second_write_or_restart_before_first_save(self):
        ui.kitchen_nodes.side_effect = plan()[:4] + [frame("Обновляем план…")] * 16
        with self.assertRaisesRegex(RuntimeError, "saved-1 failed .loading"):
            ui.plan_and_buy()
        self.assertEqual(self.taps(), [101, 102, 103])
        ui.launch.assert_called_once()

    def test_first_card_cannot_confirm_second_save(self):
        ui.kitchen_nodes.side_effect = plan() + [frame("Завтрак · Oats", "Всё есть")] * 16
        with self.assertRaisesRegex(RuntimeError, "saved-2 failed .covered"):
            ui.plan_and_buy()
        self.assertEqual(self.taps(), list(range(101, 107)))
        ui.launch.assert_called_once()
        ui.enter.assert_not_called()

    def test_read_error_blocks_restart(self):
        ui.kitchen_nodes.side_effect = plan() + [frame("Повторить чтение", "private")]
        with self.assertRaisesRegex(RuntimeError, r"^Kitchen saved-2 failed \(read-error\)$"):
            ui.plan_and_buy()
        ui.launch.assert_called_once()
        ui.enter.assert_not_called()

    def test_day_change_blocks_purchase(self):
        ui.kitchen_nodes.side_effect = plan() + [frame("Завтрак · Oats", "Не хватает: 1")]
        ui.shell.side_effect = lambda *args: (
            "2026-03-07" if args == ("date", "+%F") and ui.launch.call_count == 2 else DAY)
        with self.assertRaisesRegex(RuntimeError, "date changed"):
            ui.plan_and_buy()
        ui.enter.assert_not_called()

    def test_incorrect_or_unrelated_summary_never_bought(self):
        ui.kitchen_nodes.return_value = frame("Внести покупку", "private") + frame(OFFER)
        with self.assertRaisesRegex(RuntimeError, r"^Kitchen offer failed \(unexpected-offer\)$"):
            ui.kitchen_wait("offer", "Внести покупку", press=True, summary=OFFER)
        ui.shell.assert_not_called()

    def test_dump_retry_but_never_retry_uncertain_tap(self):
        ui.kitchen_nodes.side_effect = [subprocess.TimeoutExpired("dump", 1), frame("Сохранить в плане")]
        ui.shell.side_effect = subprocess.TimeoutExpired("tap", 1)
        with self.assertRaises(subprocess.TimeoutExpired):
            ui.kitchen_wait("save-1", "Сохранить в плане", press=True)
        ui.shell.assert_called_once_with("input", "tap", 500, 100)

    def test_android_multiline_semantics_and_foreign_nodes(self):
        xml = ('<hierarchy><node package="other" text="Внести покупку" bounds="[1,1][2,2]"/>'
               '<node package="eatland.client" text="Внести покупку" bounds="[0,0][0,0]"/>'
               f'<node package="eatland.client" content-desc="Внести покупку&#10;{OFFER}" '
               'bounds="[20,100][80,200]" enabled="true"/></hierarchy>')
        with patch.object(ui, "kitchen_nodes", self.original_nodes), patch.object(ui, "adb", return_value=xml):
            ui.kitchen_wait("offer", "Внести покупку", press=True, summary=OFFER)
        self.assertEqual(self.taps(), [150])

    original_nodes = staticmethod(ui.kitchen_nodes)
