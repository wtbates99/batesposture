# PyInstaller recipe. On a Mac run packaging/build-mac.sh; on Windows run
# uv run --with pyinstaller pyinstaller packaging/batesposture.spec
import sys
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, copy_metadata

from batesposture.ml.pose_detector import _model_path

root = Path(SPECPATH).parent
version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
static = root / "batesposture" / "static"

a = Analysis(
    [str(root / "packaging" / "start.py")],
    pathex=[str(root)],
    datas=[
        (str(static), "batesposture/static"),
        (str(root / "LICENSE"), "."),
        (_model_path(1), "models"),  # the default model, so first launch works offline
    ]
    # The libraries' license texts have to ship with them.
    + copy_metadata("batesposture", recursive=True)
    + collect_data_files("cv2", includes=["LICENSE*"]),
    binaries=collect_dynamic_libs("mediapipe"),
    hiddenimports=["plyer.platforms.win.notification"] if sys.platform == "win32" else [],
    excludes=["tkinter", "matplotlib"],  # start.py explains matplotlib
)
if sys.platform == "darwin" and any("libavcodec" in name for name, *_ in a.binaries):
    raise SystemExit("This OpenCV carries GPL FFmpeg; use packaging/build-mac.sh")
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    exclude_binaries=True,
    name="BatesPosture",
    console=False,
    icon=str(static / "icon.ico") if sys.platform == "win32" else None,
)
folder = COLLECT(exe, a.binaries, a.datas, name="BatesPosture")

if sys.platform == "darwin":
    BUNDLE(
        folder,
        name="BatesPosture.app",
        icon=str(static / "icon.png"),
        bundle_identifier="com.palanbates.batesposture",
        version=version,
        info_plist={
            # macOS stops an app that opens the camera without saying why.
            "NSCameraUsageDescription": "BatesPosture looks at how you sit. The picture stays on this computer.",
            "LSUIElement": True,  # lives in the menu bar, not the Dock
        },
    )
