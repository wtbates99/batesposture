#!/bin/sh
# Builds dist/BatesPosture-mac.dmg without touching .venv.
#
# OpenCV's Mac wheel carries a GPL build of FFmpeg, which cannot ship under this
# app's license. The camera uses AVFoundation, so build OpenCV without FFmpeg.
set -eu
cd "$(dirname "$0")/.."

export UV_PROJECT_ENVIRONMENT="${UV_PROJECT_ENVIRONMENT:-build/mac-venv}"
export MACOSX_DEPLOYMENT_TARGET=13.0
export CMAKE_BUILD_PARALLEL_LEVEL="${CMAKE_BUILD_PARALLEL_LEVEL:-$(sysctl -n hw.ncpu)}"
# flann and features2d are unused, but OpenCV's Python bindings do not build without them.
export CMAKE_ARGS="-DBUILD_LIST=core,imgproc,imgcodecs,videoio,flann,features2d,python3 \
-DWITH_FFMPEG=OFF -DWITH_GSTREAMER=OFF -DWITH_AVIF=OFF -DWITH_JPEG=OFF -DWITH_PNG=OFF \
-DWITH_TIFF=OFF -DWITH_WEBP=OFF -DWITH_OPENEXR=OFF -DWITH_OPENJPEG=OFF \
-DWITH_JASPER=OFF -DWITH_LAPACK=OFF"

uv sync --locked --no-dev --no-binary-package opencv-contrib-python
uv run --no-sync --with pyinstaller==6.22.3 \
    pyinstaller --noconfirm packaging/batesposture.spec
QT_QPA_PLATFORM=offscreen dist/BatesPosture.app/Contents/MacOS/BatesPosture --self-check

# The disk image shows the app beside a link to Applications, to drag it across.
rm -rf build/dmg
mkdir -p build/dmg
cp -R dist/BatesPosture.app build/dmg/
ln -s /Applications build/dmg/Applications
hdiutil create -quiet -ov -volname BatesPosture -srcfolder build/dmg -format UDZO \
    dist/BatesPosture-mac.dmg
