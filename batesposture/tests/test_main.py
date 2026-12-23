from __future__ import annotations

import inspect
import os
import socket

import pytest

import batesposture

from .. import main as main_module


def test_package_imports_mediapipe_compat():
    source = inspect.getsource(batesposture)

    assert "from .ml import mediapipe_compat" in source


def test_mediapipe_compat_imports_before_pyside6():
    source = inspect.getsource(main_module)

    assert source.index("from .ml import mediapipe_compat") < source.index(
        "from PySide6.QtCore import QLockFile"
    )


def test_only_one_copy_runs(tmp_path, monkeypatch):
    path = str(tmp_path / "batesposture.lock")
    monkeypatch.setattr(main_module, "_process_looks_like_batesposture", lambda _: True)

    first = main_module._acquire_single_instance_lock(path)
    assert first is not None
    assert main_module._acquire_single_instance_lock(path) is None

    first.unlock()
    assert main_module._acquire_single_instance_lock(path) is not None


@pytest.mark.parametrize("pid", [str(os.getppid()), "99999999", "junk"])
def test_a_lock_file_left_by_a_crash_is_replaced(tmp_path, monkeypatch, pid):
    """The old process number may be gone, reused by another program, or unreadable."""
    path = tmp_path / "batesposture.lock"
    path.write_text(f"{pid}\nBatesPosture\n{socket.gethostname()}\n")
    monkeypatch.setattr(
        main_module, "_process_looks_like_batesposture", lambda _: False
    )

    assert main_module._acquire_single_instance_lock(str(path)) is not None
