import sys
import threading
import time
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw
import pystray
from pystray import MenuItem as item
from vistle import __version__, __build__
from vistle.audio import AudioCapture
from vistle.config import VistleConfig, PhraseConfig
from vistle.engine import WakeWordEngine
from vistle.actions import ActionExecutor
from vistle.ui.enrollment_gui import EnrollmentWindow
from vistle.ui.settings_gui import SettingsWindow

IS_MAC = sys.platform == "darwin"

_ICON_DIR = Path(__file__).resolve().parent / "assets" / "icons"


def _open_icon(*names: str) -> Optional[Image.Image]:
    for name in names:
        path = _ICON_DIR / name
        if path.is_file():
            return Image.open(path).convert("RGBA")
    return None


def _enable_mac_template(icon) -> None:
    """Treat the menu bar image as a template so it follows light/dark status menus."""
    if not IS_MAC:
        return
    try:
        item_ = getattr(icon, "_status_item", None)
        if item_ is None:
            return
        button = item_.button() if hasattr(item_, "button") else None
        image = button.image() if button is not None else item_.image()
        if image is None:
            return
        image.setTemplate_(True)
        if button is not None:
            button.setImage_(image)
        else:
            item_.setImage_(image)
    except Exception as e:
        print(f"[Vistle Tray] Could not set menu bar template icon: {e}")


def _on_main_thread(fn):
    """AppKit objects (the menu bar icon) must only be touched from the main thread on macOS."""
    if IS_MAC:
        try:
            from PyObjCTools import AppHelper
            AppHelper.callAfter(fn)
            return
        except Exception:
            pass
    fn()


class TrayApp:
    """
    Vistle background system tray host.
    Runs silently in the Windows taskbar notification area.
    """
    def __init__(self, background: bool = False):
        # background=True is the Windows sign-in launch: stay in the tray, no window.
        self.background = background
        self.config = VistleConfig.load()
        self.audio_capture = AudioCapture(device_name_or_index=self.config.preferred_microphone)

        self.action_executor = ActionExecutor(
            on_action_started=self._on_action_started,
            on_action_finished=self._on_action_finished
        )

        self.engine = WakeWordEngine(
            audio_capture=self.audio_capture,
            config=self.config,
            on_wake_detected=self._on_wake_detected,
            on_status_change=self._on_status_change
        )

        self._icon: pystray.Icon = None
        self._ui_ready = False
        self._quitting = False

    def _create_icon_image(self, active: bool = True) -> Image.Image:
        """Menu bar / tray mark. On Mac this is a black template image; on Windows
        it is the indigo whistle with a listening-state dot."""
        if IS_MAC:
            image = _open_icon("trayTemplate@2x.png", "trayTemplate-64.png", "trayTemplate.png")
            if image is not None:
                return image
        else:
            image = _open_icon("tray-64.png", "tray-32.png", "tray-16.png")
            if image is not None:
                image = image.copy()
                draw = ImageDraw.Draw(image)
                w, h = image.size
                r = max(5, w // 8)
                pad = max(1, w // 32)
                # Bottom-right, clear of the sound waves in the upper-right.
                box = [w - r - pad, h - r - pad, w - pad, h - pad]
                fill = (16, 185, 129, 255) if active else (239, 68, 68, 255)
                draw.ellipse(box, fill=fill, outline=(255, 255, 255, 230), width=max(1, w // 32))
                return image

        # Fallback if the bundled PNGs are missing (dev trees).
        image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle([4, 4, 60, 60], radius=16, fill=(75, 63, 245, 255))
        return image

    def _on_wake_detected(self, phrase: PhraseConfig):
        self.engine.pause()
        if self._icon and not IS_MAC:
            # On macOS the menu bar icon already changes; a notification per trigger is noise.
            try:
                self._icon.notify(
                    title=f"Vistle — '{phrase.phrase}'",
                    message=f"Triggering {phrase.name}..."
                )
            except Exception as e:
                print(f"[Vistle Tray] Notification failed: {e}")
        self.action_executor.execute(phrase)

    def _on_action_started(self, phrase: PhraseConfig):
        pass

    def _on_action_finished(self, phrase: PhraseConfig):
        print(f"[Vistle Tray] Target application closed. Instantly resuming wake listening.")
        self.engine.resume()

    def _on_status_change(self, status: str):
        if self._icon:
            is_active = (status == "Listening")
            icon = self._icon

            def apply():
                icon.icon = self._create_icon_image(active=is_active)
                icon.title = f"Vistle — {status}"
                _enable_mac_template(icon)
            _on_main_thread(apply)

    def _toggle_listening(self, icon, item):
        if self.engine.is_calibrating:
            return
        if self.engine.is_listening:
            self.engine.stop()
        else:
            if getattr(self.engine, '_is_paused', False):
                self.engine.resume()
            else:
                self.engine.start()

    def _reload(self, *_args):
        self.config = VistleConfig.load()
        self.engine.reload_phrases()
        # A saved trigger must start working right away, even if the mic could
        # not be opened at launch.
        try:
            self.engine.ensure_listening()
        except Exception as e:
            print(f"[Vistle Tray] Could not start listening after save: {e}")

    def _watchdog(self):
        """Every few seconds: retry a failed mic start, restart a dead stream, log health."""
        ticks = 0
        while not self._quitting:
            time.sleep(5)
            ticks += 1
            try:
                eng = self.engine
                if eng.is_calibrating:
                    continue
                eng.ensure_listening()
                eng.follow_default_mic()
                stale = (
                    eng._is_listening and not eng._is_paused and self.audio_capture.is_running
                    and eng.last_frame_at and time.monotonic() - eng.last_frame_at > 6
                )
                if stale:
                    print("[Vistle Tray] Microphone stream went quiet; reopening it.")
                    self.audio_capture.stop()
                    refresh = getattr(self.audio_capture, "request_device_refresh", None)
                    if refresh:
                        refresh()  # the mic may have been unplugged; re-read the device list
                    try:
                        self.audio_capture.start()
                    except Exception as e:
                        # The mic stays closed, so is_listening reads False and the
                        # next tick's ensure_listening() tries again.
                        print(f"[Vistle Tray] Could not reopen the microphone: {e}")
                        eng.last_error = str(e)
                        self._on_status_change("Error")
                if ticks % 12 == 0:
                    print(eng.health_line())
            except Exception as e:
                print(f"[Vistle Tray] Watchdog error: {e}")

    def _open_enrollment(self, icon=None, item=None):
        from vistle.ui.host import reveal
        if not reveal("enroll"):
            print("[Vistle] Window is not ready yet.")

    def _open_settings(self, icon=None, item=None):
        from vistle.ui.host import reveal
        if not reveal("hub"):
            print("[Vistle] Window is not ready yet.")

    def _show_about(self, icon, item):
        msg = (
            f"Vistle v{__version__} ({__build__})\n\n"
            "Hands-free voice triggers for Windows and macOS.\n"
            "Works offline. Audio never leaves this computer.\n"
            "Audio is never saved.\n\n"
            "Trigger Wispr Flow or any desktop action with your voice."
        )
        if self._icon:
            try:
                self._icon.notify(title="About Vistle", message=msg)
            except Exception as e:
                print(f"[Vistle Tray] Notification failed: {e}")

    def _exit_app(self, icon, item):
        print("[Vistle] Exiting...")
        self._quitting = True
        self.engine.stop()
        self.audio_capture.stop()
        self.action_executor.stop()
        try:
            from vistle.ui.host import shutdown
            shutdown()
        except Exception:
            pass
        icon.stop()

    def run(self):
        menu = pystray.Menu(
            item("Listening", self._toggle_listening, checked=lambda item: self.engine.is_listening),
            pystray.Menu.SEPARATOR,
            item("New shortcut…", self._open_enrollment),
            item("Dashboard...", self._open_settings, default=True),  # left-click opens it
            pystray.Menu.SEPARATOR,
            item("About Vistle", self._show_about),
            item("Exit", self._exit_app)
        )

        self._icon = pystray.Icon(
            "Vistle",
            self._create_icon_image(active=self.config.start_listening_on_launch and self.engine.has_enabled_phrases()),
            "Vistle — Voice Trigger",
            menu=menu
        )

        self.enrollment = EnrollmentWindow(
            None,
            self.audio_capture,
            self.config,
            on_phrase_saved=self._reload,
            on_config_changed=self._reload,
        )
        self.settings = SettingsWindow(
            None,
            self.audio_capture,
            self.config,
            on_config_changed=self._reload,
            enrollment=self.enrollment,
        )
        self.settings.engine = self.engine

        if self.config.start_listening_on_launch and self.engine.has_enabled_phrases():
            self.engine.start()
            print(self.engine.health_line())
        threading.Thread(target=self._watchdog, daemon=True).start()

        start_view = "enroll" if len(self.config.phrases) == 0 else "hub"
        if start_view == "enroll":
            print("[Vistle] No phrases enrolled yet. Opening setup...")

        if IS_MAC:
            # pywebview's Cocoa loop owns the main thread and NSApplication.
            # pystray's darwin backend shares that NSApplication: run_detached()
            # registers the icon without starting a second loop. The icon is made
            # visible here, on the main thread, instead of in pystray's setup thread.
            self._icon.run_detached(setup=lambda icon: None)
            self._icon.visible = True
            _enable_mac_template(self._icon)
            try:
                from vistle.hotkey import accessibility_trusted
                if self.config.phrases and not accessibility_trusted(prompt=False):
                    print("[Vistle] Accessibility permission not granted yet. Key presses will be dropped.")
            except Exception as e:
                print(f"[Vistle] Accessibility check failed: {e}")
            print("[Vistle] Running in the menu bar.")
        else:
            threading.Thread(target=self._icon.run, daemon=True).start()
            print("[Vistle] Running in system tray.")

        from vistle.ui.host import launch
        launch(
            self.enrollment,
            self.settings,
            start_view="hub" if start_view == "hub" else "enroll",
            start_hidden=self.background and start_view == "hub",
        )
