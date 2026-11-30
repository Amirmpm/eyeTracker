# PyInstaller onedir specification for the Windows distribution.
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

ROOT = Path(SPECPATH)
app_data = []
app_binaries = []
hidden_imports = []

# MediaPipe Tasks uses native runtime modules and packaged task metadata. Collect
# its package resources explicitly so a frozen build works without Python.
mp_data, mp_binaries, mp_hidden = collect_all("mediapipe")
app_data += mp_data
app_binaries += mp_binaries
hidden_imports += mp_hidden
hidden_imports += collect_submodules("mediapipe.tasks")

# Scikit-learn's estimator modules and licenses are discovered dynamically.
sk_data, sk_binaries, sk_hidden = collect_all("sklearn")
app_data += sk_data
app_binaries += sk_binaries
hidden_imports += sk_hidden
hidden_imports += collect_submodules("sklearn.linear_model")
hidden_imports += collect_submodules("sklearn.preprocessing")
hidden_imports += collect_submodules("sklearn.ensemble")
hidden_imports += collect_submodules("sklearn.svm")

app_data += copy_metadata("mediapipe")
app_data += copy_metadata("scikit-learn")
app_data += [
    (str(ROOT / "models" / "face_landmarker.task"), "models"),
    (str(ROOT / "assets" / "gazepilot.svg"), "assets"),
    (str(ROOT / "assets" / "gazepilot.png"), "assets"),
    (str(ROOT / "README.md"), "."),
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
    (str(ROOT / "models" / "MODEL_NOTICE.md"), "models"),
    (str(ROOT / "docs" / "ARCHITECTURE.md"), "docs"),
    (str(ROOT / "docs" / "ACCURACY.md"), "docs"),
    (str(ROOT / "docs" / "USER_GUIDE.md"), "docs"),
    (str(ROOT / "docs" / "KNOWN_LIMITATIONS.md"), "docs"),
    (str(ROOT / "docs" / "RELEASE_NOTES.md"), "docs"),
    (str(ROOT / "docs" / "WINDOWS_RELEASE.md"), "docs"),
]

analysis = Analysis(
    [str(ROOT / "run_app.py")],
    pathex=[str(ROOT)],
    binaries=app_binaries,
    datas=app_data,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "notebook", "IPython", "pytest", "ruff"],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="GazePilot",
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
    icon=str(ROOT / "assets" / "gazepilot.ico"),
    version=str(ROOT / "installer" / "version_info.txt"),
)
collect = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="GazePilot",
)
