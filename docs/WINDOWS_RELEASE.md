# Windows release and verification

## Packaging design

Target is Windows 11 x64, with Windows 10 x64 expected to work where its webcam driver and Qt runtime are supported. The source uses Python 3.11; the end-user build is bundled and does not require a separately installed Python.

- PyInstaller `--onedir` output is used as the portable application folder. It includes the Python runtime, Qt/PySide6, MediaPipe, OpenCV, scikit-learn, and the SHA-256-verified `face_landmarker.task` asset.
- Inno Setup wraps that folder in a per-user-capable installer with Start Menu shortcut, optional desktop shortcut, uninstall entry, version/icon resources, and license text.
- `scripts/build_windows.ps1` builds local artifacts, runs Ruff/pytest/compile checks and an offscreen Qt window-construction smoke test, verifies the frozen runtime in the build folder and portable archive, then performs a silent install/health-check/uninstall smoke test. `.github/workflows/build-windows.yml` runs the same source and packaged checks on `windows-latest`, uploads a 30-day Actions artifact, and creates a GitHub Release when a `v*` tag is pushed.
- Release artifacts include `GazePilot-Setup-0.1.0-win-x64.exe`, `GazePilot-portable-0.1.0-win-x64.zip`, and `SHA256SUMS.txt`.

## Size expectations

A self-contained, offline Windows package must bundle the Python runtime, Qt, OpenCV, MediaPipe, NumPy, scikit-learn, and the landmark model. The prior diagnostic artifact was about 187 MB; that size is primarily the native runtimes and libraries, not the icon or application source. A roughly 2 MB download could only be a bootstrapper that fetches the much larger runtime and model on first use, and would require internet. Do not describe that as a 2 MB standalone/offline release.

## Build locally

On a clean Windows 10/11 x64 system:

1. Install 64-bit Python 3.11 and Inno Setup 6.
2. Clone this repository and open PowerShell in the repository root.
3. Run `Set-ExecutionPolicy -Scope Process Bypass` if the local policy blocks the script.
4. Run `./scripts/build_windows.ps1`.
5. Check the returned files in `dist/`; verify them with `Get-FileHash -Algorithm SHA256` or `certutil -hashfile <file> SHA256` against `dist/SHA256SUMS.txt`.

The build downloads the model at build time from the upstream model URL and verifies a pinned SHA-256 before packaging. Normal application operation does not use the network.

## Publish through GitHub Actions

1. Update the version in `gaze_tracker/__init__.py`, `pyproject.toml`, `installer/version_info.txt`, `installer/GazePilot.iss`, and the release workflow artifact names.
2. Run the `Build Windows release` workflow using `workflow_dispatch` to create test artifacts.
3. Download and test the workflow artifact on a clean Windows 11 machine (and Windows 10 if available).
4. When the test is approved, push a version tag such as `v0.1.0` on the current source branch. The tag workflow builds and creates the GitHub Release.
5. Verify the release page and uploaded file hashes. Do not describe a release as published until the release page and files are confirmed.

## Current verification status (2026-11-30)

The latest Windows Actions run, [46570595879](https://github.com/Amirmpm/eyeTracker/actions/runs/46570595879) on commit `8acc6c5`, passed dependency installation, model checksum verification, source checks, the offscreen UI smoke test, head-pose/preview/calibration regression tests, source and frozen-runtime health checks, portable-archive extraction/health check, silent installer and uninstaller smoke tests, and checksum generation. The workflow uploaded a `GazePilot-Windows-x64` artifact that expires on 2026-12-31. This is a CI artifact, not a public GitHub Release.

The combined Actions artifact archive is **310,994,517 bytes** (about 311 MB / 296.5 MiB) and contains the Windows installer, portable ZIP, and checksums. That is far above the requested ~2 MB target. A 2 MB download would need to be an online bootstrapper that fetches the much larger runtime/model; it would not be a standalone or offline installation. The exact individual installer and portable-ZIP sizes are not represented by the combined artifact size.

Automated packaging checks are now green, but they do not verify webcam permissions/drivers, all calibration interactions, multi-monitor behavior, or real-user tracking accuracy. No version tag or public GitHub Release has been published. Complete the manual testing gate below before publication.

## Required manual release gate

Before publishing, test the built installer and portable bundle on clean Windows x64 machines without Python installed:

- installation, desktop/Start Menu shortcuts, first launch, uninstallation, and data-directory behavior;
- camera selection, camera privacy permission, no-camera error, busy-camera error, webcam initialization, and clean shutdown;
- model asset loading with internet disconnected;
- full-screen calibration across all 13 targets, poor-sample rejection, repeat/previous target, save/reload profile, and active-profile deletion;
- live processing at each capture resolution, pause/resume/stop, confidence-hidden behavior, overlay click-through, and Windows display scaling;
- independent validation, report persistence, display-region metrics, and optional angular estimate;
- two-monitor setup with a secondary display to the left of the primary and mixed DPI scaling;
- event log / bundled DLL check, antivirus scan, file hashes, and clean uninstall.

The Linux workspace used for source/core tests has no Windows desktop or camera. This manual gate is still open; packaging configuration is not evidence of runtime success.
