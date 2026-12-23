# -*- mode: python ; coding: utf-8 -*-
import re

# Qt parts Luma never loads. Removing them roughly halves the release folder.
# After any change here, run the packaged selftest (Build.bat does this) before shipping.
UNUSED = re.compile("|".join([
    r"opengl32sw\.dll$",                                   # software OpenGL fallback; Qt Quick uses Direct3D 11
    r"qt6widgets\.dll$", r"qtwidgets\.pyd$", r"multimediawidgets", r"openglwidgets",
    r"qt63d", r"qml/qt3d/", r"qml/qtquick/scene[23]d/",
    r"qt6charts", r"qml/qtcharts/", r"qt6datavisualization", r"qml/qtdatavisualization/",
    r"qt6graphs", r"qml/qtgraphs", r"qt6location", r"qml/qtlocation/", r"qt6positioning", r"qml/qtpositioning/",
    r"qt6quick3d(physics|xr|spatialaudio|particles|particleeffects)", r"qt6spatialaudio",
    r"qml/qtquick3d/(physics|xr|spatialaudio|particles3d|particleeffects|materialeditor|lightmapviewer|designer|assetutils)/",
    r"qt6quickcontrols2(fluentwinui3|imagine|universal|fusion|windows|native)",
    r"qml/qtquick/controls/(fluentwinui3|imagine|universal|fusion|windows|native|designer)/",
    r"qt6quicknativestyle", r"qml/qtquick/nativestyle/",
    r"qt6labs", r"qml/qt/labs/",
    r"virtualkeyboard", r"plugins/platforminputcontexts/",
    r"qml/qt5compat/", r"qt6core5compat",
    r"qt6(websockets|texttospeech|sensors|scxml|statemachine|remoteobjects|webchannel|webview|sql|test|quicktest)",
    r"qml/qt(websockets|texttospeech|sensors|scxml|remoteobjects|webchannel|webview|test)/",
    r"qml/qtqml/statemachine", r"qt6quicktimeline", r"qml/qtquick/timeline/", r"qml/qtquick/particles/", r"qt6quickparticles",
    r"qt6qmldesignsupport", r"qt6quickshapesdesignhelpers", r"qml/qtquick/tooling/", r"plugins/qmltooling/",
    r"libssl", r"libcrypto", r"_ssl\.pyd$", r"_hashlib\.pyd$", r"plugins/tls/", r"plugins/networkinformation/",
    r"plugins/styles/", r"/translations/", r"webengine",
]), re.I)


def keep(entry):
    return not UNUSED.search(entry[0].replace("\\", "/"))


import sys
sys.path.insert(0, SPECPATH)
from version import VERSION, numbers
from PyInstaller.utils.win32.versioninfo import (VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable,
                                                 StringStruct, VarFileInfo, VarStruct)

# File properties of Luma.exe (Explorer > Properties > Details), from the VERSION file.
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers(), prodvers=numbers(), mask=0x3F, flags=0x0, OS=0x40004,
                      fileType=0x1, subtype=0x0, date=(0, 0)),
    kids=[StringFileInfo([StringTable("040904B0", [
              StringStruct("CompanyName", "Luma"), StringStruct("FileDescription", "Luma personal library"),
              StringStruct("FileVersion", VERSION), StringStruct("InternalName", "Luma"),
              StringStruct("LegalCopyright", "Copyright (c) 2026 Akshay Shah. MIT License."),
              StringStruct("OriginalFilename", "Luma.exe"), StringStruct("ProductName", "Luma"),
              StringStruct("ProductVersion", VERSION)])]),
          VarFileInfo([VarStruct("Translation", [1033, 1200])])])

a = Analysis(
    ['desktop.py'],
    pathex=[],
    binaries=[('luma_eq.dll', '.')],
    datas=[('luma.ico', '.'), ('VERSION', '.'), ('Main.qml', '.'), ('Orbit.qml', '.'), ('City.qml', '.'), ('ui/*.qml', 'ui')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6.QtWebEngineCore', 'PySide6.QtWebEngineQuick', 'PySide6.QtWidgets',
              'PySide6.QtMultimediaWidgets', 'PySide6.QtOpenGLWidgets', 'tkinter', 'unittest', 'pydoc', 'ssl'],
    noarchive=False,
    optimize=0,
)
a.binaries = [x for x in a.binaries if keep(x)]
a.datas = [x for x in a.datas if keep(x)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Luma',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['luma.ico'],
    version=version_info,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Luma',
)
