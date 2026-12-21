"""macOS 支援的無 UI 單元測試；不會註冊全域熱鍵、開啟麥克風或啟動托盤。"""

from __future__ import annotations

import os
import plistlib
import queue
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from voice_input import autostart, config
from voice_input.clipboard import ClipboardError, ClipboardPaster
from voice_input.hotkey_base import (
    HotkeyError,
    hotkey_display_name,
    resolve_hotkey_name,
)
from voice_input.hotkey_macos import MacHotkeyListener


def _drain(listener: MacHotkeyListener) -> list[str]:
    events: list[str] = []
    while True:
        try:
            events.append(listener._events.get_nowait())
        except queue.Empty:
            return events


class HotkeyNamesTests(unittest.TestCase):
    def test_aliases_are_normalised(self) -> None:
        for raw in ("right alt", "right_alt", "rightalt", "alt_r", "option"):
            self.assertEqual(resolve_hotkey_name(raw), "right alt")
        self.assertEqual(resolve_hotkey_name("F9"), "f9")

    def test_unknown_hotkey_is_rejected(self) -> None:
        with self.assertRaises(HotkeyError):
            resolve_hotkey_name("left ctrl")

    def test_option_label_on_macos(self) -> None:
        with mock.patch("voice_input.hotkey_base.sys.platform", "darwin"):
            self.assertEqual(hotkey_display_name("right alt"), "右 Option")
        with mock.patch("voice_input.hotkey_base.sys.platform", "win32"):
            self.assertEqual(hotkey_display_name("right alt"), "右 Alt")
        self.assertEqual(hotkey_display_name("f9"), "F9")


class MacHotkeyStateTests(unittest.TestCase):
    def test_right_option_press_and_release(self) -> None:
        listener = MacHotkeyListener("right alt", lambda: None, lambda: None)
        self.assertTrue(listener._handle_key_state(61, True))
        self.assertTrue(listener._handle_key_state(61, True))  # 系統重複事件
        self.assertTrue(listener._handle_key_state(61, False))
        self.assertEqual(_drain(listener), ["press", "release"])

    def test_left_option_is_not_captured(self) -> None:
        listener = MacHotkeyListener("right alt", lambda: None, lambda: None)
        self.assertFalse(listener._handle_key_state(58, True))
        self.assertEqual(_drain(listener), [])

    def test_f_key_ignores_autorepeat_and_can_be_switched(self) -> None:
        listener = MacHotkeyListener("f9", lambda: None, lambda: None)
        self.assertTrue(listener._handle_key_state(101, True))
        self.assertTrue(listener._handle_key_state(101, True, is_repeat=True))
        self.assertTrue(listener._handle_key_state(101, False))
        self.assertEqual(_drain(listener), ["press", "release"])

        listener.set_hotkey("f10")
        self.assertFalse(listener._handle_key_state(101, True))
        self.assertTrue(listener._handle_key_state(109, True))
        self.assertEqual(_drain(listener), ["press"])

    def test_unmatched_key_is_not_captured(self) -> None:
        listener = MacHotkeyListener("f9", lambda: None, lambda: None)
        self.assertFalse(listener._handle_key_state(0, True))
        self.assertEqual(_drain(listener), [])


@unittest.skipUnless(os.name == "posix", "macOS 路徑測試只在 POSIX 環境執行")
class MacFilesystemTests(unittest.TestCase):
    def test_frozen_user_data_dir_on_macos(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            fake_executable = "/Applications/CantoneseVoiceInput.app/Contents/MacOS/CantoneseVoiceInput"
            fake_bundle = str(Path(temp) / "bundle")
            with (
                mock.patch.dict(os.environ, {"HOME": temp}),
                mock.patch.object(sys, "platform", "darwin"),
                mock.patch.object(sys, "frozen", True, create=True),
                mock.patch.object(sys, "executable", fake_executable),
                mock.patch.object(sys, "_MEIPASS", fake_bundle, create=True),
            ):
                app_dir, bundle_dir, user_dir = config._runtime_dirs()
        self.assertEqual(app_dir, Path(fake_executable).parent.resolve())
        self.assertEqual(bundle_dir, Path(fake_bundle).resolve())
        self.assertEqual(
            user_dir,
            Path(temp) / "Library" / "Application Support" / "CantoneseVoiceInput",
        )

    def test_launch_agent_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            with (
                mock.patch.dict(os.environ, {"HOME": temp}),
                mock.patch.object(sys, "platform", "darwin"),
            ):
                self.assertFalse(autostart.is_enabled())
                autostart.set_enabled(True)
                self.assertTrue(autostart.is_enabled())
                plist_path = Path(temp) / "Library" / "LaunchAgents" / "com.cantonesevoiceinput.plist"
                with plist_path.open("rb") as plist_file:
                    payload = plistlib.load(plist_file)
                self.assertEqual(payload["Label"], "com.cantonesevoiceinput")
                self.assertEqual(payload["ProgramArguments"][0], sys.executable)
                self.assertTrue(payload["ProgramArguments"][1].endswith("/main.py"))
                self.assertTrue(payload["RunAtLoad"])
                self.assertEqual(payload["LimitLoadToSessionType"], "Aqua")
                autostart.set_enabled(False)
                self.assertFalse(autostart.is_enabled())
                self.assertFalse(plist_path.exists())


class ClipboardShortcutTests(unittest.TestCase):
    def _paster(self) -> tuple[ClipboardPaster, mock.MagicMock]:
        keyboard = mock.MagicMock()
        paster = ClipboardPaster.__new__(ClipboardPaster)
        paster._keyboard = keyboard
        return paster, keyboard

    def test_macos_uses_command_v(self) -> None:
        paster, keyboard = self._paster()
        with mock.patch("voice_input.clipboard.sys.platform", "darwin"):
            paster._send_paste_shortcut()
        from pynput.keyboard import Key

        keyboard.pressed.assert_called_once_with(Key.cmd)
        keyboard.press.assert_called_once_with("v")
        keyboard.release.assert_called_once_with("v")

    def test_windows_uses_control_v(self) -> None:
        paster, keyboard = self._paster()
        with mock.patch("voice_input.clipboard.sys.platform", "win32"):
            paster._send_paste_shortcut()
        from pynput.keyboard import Key

        keyboard.pressed.assert_called_once_with(Key.ctrl)

    @unittest.skipUnless(sys.platform == "darwin", "只在 macOS 檢查輔助使用權限")
    def test_missing_accessibility_has_actionable_error(self) -> None:
        with mock.patch("ApplicationServices.AXIsProcessTrusted", return_value=False):
            with self.assertRaises(ClipboardError) as context:
                ClipboardPaster._require_macos_accessibility()
        self.assertIn("輔助使用", str(context.exception))


@unittest.skipUnless(sys.platform == "darwin", "只在 macOS 檢查單一實例檔案鎖")
class SingleInstanceTests(unittest.TestCase):
    def test_second_instance_is_rejected_until_lock_is_released(self) -> None:
        import main

        with tempfile.TemporaryDirectory() as temp:
            with mock.patch.object(main, "USER_DATA_DIR", Path(temp)):
                try:
                    self.assertTrue(main._acquire_single_instance())
                    self.assertFalse(main._acquire_single_instance())
                finally:
                    main._release_single_instance()
                self.assertTrue(main._acquire_single_instance())
                main._release_single_instance()


if __name__ == "__main__":
    unittest.main()
