from __future__ import annotations

from collections.abc import Callable
from time import monotonic

from .platform_notification import send_notification
from .settings_service import SettingsService


class NotificationService:
    """Sends desktop notifications for posture alerts and tracking status changes.

    Respects ``notifications_enabled`` and ``focus_mode_enabled`` runtime settings.
    Implements a cooldown (``notification_cooldown`` seconds, default 300) to prevent
    repeated alerts during sustained poor posture.
    """

    def __init__(self, settings: SettingsService, icon_path: str) -> None:
        self._settings = settings
        self._icon_path = icon_path
        self._last_notification_time: float = 0.0
        self._snoozed_until: float = 0.0
        self.show_from_app: Callable[[str, str], None] | None = None

    def _send(self, message: str, title: str) -> None:
        if self.show_from_app:
            self.show_from_app(message, title)
        else:
            send_notification(message, title, self._icon_path)

    def snooze(self, seconds: float) -> None:
        """Silence posture alerts for ``seconds`` (0 ends a snooze)."""
        self._snoozed_until = monotonic() + seconds if seconds > 0 else 0.0

    @property
    def snooze_remaining_s(self) -> float:
        return max(0.0, self._snoozed_until - monotonic())

    def _alerts_allowed(self) -> bool:
        runtime = self._settings.runtime
        return (
            runtime.notifications_enabled
            and not runtime.focus_mode_enabled
            and self.snooze_remaining_s == 0.0
        )

    def notify_interval_change(self, message: str) -> None:
        runtime = self._settings.runtime
        if message and runtime.notifications_enabled and not runtime.focus_mode_enabled:
            self._send(message, "Tracking Interval Changed")

    def notify_slump(self) -> None:
        """Tell the user they've slumped, unless alerts are off or one was just sent."""
        now = monotonic()
        cooldown = self._settings.runtime.notification_cooldown
        if not self._alerts_allowed() or now - self._last_notification_time <= cooldown:
            return
        self._send(self._settings.runtime.default_posture_message, "Posture Alert!")
        self._last_notification_time = now
