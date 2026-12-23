"""BatesPosture package initialization."""

# Import MediaPipe before project PySide6 modules on Windows. MediaPipe wheels can
# fail DLL initialization when PySide6 is loaded first in the same process.
from .ml import mediapipe_compat as _mediapipe_compat  # noqa: F401
