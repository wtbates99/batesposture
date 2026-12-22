from __future__ import annotations

from unittest.mock import patch

import pytest

from ..services.notification_service import NotificationService
from ..services.settings_service import SettingsService


@pytest.fixture
def settings_service(tmp_path):
    service = SettingsService.for_testing(tmp_path / "settings.ini")
    service.update_runtime(notifications_enabled=True, focus_mode_enabled=False)
    return service


@pytest.fixture
def notification_service(settings_service):
    return NotificationService(settings_service, "/mock/icon.png")


_MONOTONIC = "batesposture.services.notification_service.monotonic"
_SEND = "batesposture.services.notification_service.send_notification"


def _slump_at(service, seconds):
    with patch(_MONOTONIC, return_value=seconds):
        service.notify_slump()


@patch(_SEND)
def test_a_slump_notifies(mock_send, notification_service):
    _slump_at(notification_service, 1000.0)
    mock_send.assert_called_once_with(
        "Please sit up straight!", "Posture Alert!", "/mock/icon.png"
    )


@patch(_SEND)
def test_respects_cooldown(mock_send, notification_service, settings_service):
    settings_service.update_runtime(notification_cooldown=600)
    _slump_at(notification_service, 1000.0)
    _slump_at(notification_service, 1599.0)
    assert mock_send.call_count == 1
    _slump_at(notification_service, 1601.0)
    assert mock_send.call_count == 2


@patch(_SEND)
def test_snooze_silences_alerts_until_it_expires(mock_send, notification_service):
    with patch(_MONOTONIC, return_value=1000.0):
        notification_service.snooze(3600)
    _slump_at(notification_service, 1060.0)
    mock_send.assert_not_called()
    _slump_at(notification_service, 4700.0)
    assert mock_send.call_count == 1


@pytest.mark.parametrize(
    "setting", [{"notifications_enabled": False}, {"focus_mode_enabled": True}]
)
@patch(_SEND)
def test_switched_off_alerts_stay_silent(
    mock_send, setting, notification_service, settings_service
):
    settings_service.update_runtime(**setting)
    _slump_at(notification_service, 1000.0)
    mock_send.assert_not_called()
