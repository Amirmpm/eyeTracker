# Third-party notices

Application source is MIT-licensed in `LICENSE`. The following third-party components are used by the application or Windows packaging workflow. The versions in the release environment are pinned in `requirements.txt` and `pyproject.toml`; license notices should be revalidated when versions change.

| Component | Use | License / notice |
| --- | --- | --- |
| MediaPipe Tasks | Face Landmarker inference runtime | Apache License 2.0. See [MediaPipe](https://github.com/google-ai-edge/mediapipe) and its license files. |
| MediaPipe Face Landmarker task asset | Local 478-landmark/iris model bundle | Apache License 2.0 as identified by the upstream model distribution. The binary is downloaded at build time, checksum-pinned in `scripts/download_model.py`, and is not committed in this repository. See [`models/MODEL_NOTICE.md`](models/MODEL_NOTICE.md). |
| OpenCV | Camera capture, image conversion, approximate PnP head pose | Apache License 2.0. See [OpenCV](https://opencv.org/license/). |
| NumPy | Feature vectors and statistics | BSD 3-Clause. See [NumPy licensing](https://numpy.org/license.html). |
| scikit-learn | Calibration model candidates and evaluation | BSD 3-Clause. See [scikit-learn](https://scikit-learn.org/stable/about.html#licensing). |
| PySide6 / Qt for Python | Desktop widgets, windows, screen APIs | Available under LGPLv3/GPLv2/GPLv3 or commercial Qt terms. Review the applicable license for the distribution model. The Windows build uses a dynamic onedir bundle; do not modify Qt libraries without addressing the corresponding obligations. See [Qt licensing](https://www.qt.io/licensing/). |
| PyInstaller | Windows executable bundling | GPL with a special exception permitting distribution of generated executables under the application's terms. See [PyInstaller license](https://pyinstaller.org/en/stable/license.html). |
| Inno Setup | Windows installer builder | Inno Setup license; review the current terms for the edition used to distribute the installer. See [Inno Setup](https://jrsoftware.org/isinfo.php). |

This notice is a software inventory, not legal advice. Re-run dependency/license review before a commercial release, especially for Qt and the bundled model asset.
