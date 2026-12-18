# Katon / KatonMacro — Windows starter build

## Run from source
1. Install Python 3.10+ on Windows.
2. Open this folder in File Explorer.
3. Double-click `build_windows.bat` to install dependencies and build `dist\Katon.exe`.

## Features in this build
- No login screen or account required.
- Cute cat app icon.
- Auto clicker with left/right/middle click and 1–1000 CPS.
- F6 emergency stop.
- KatonMacro editor with a custom image for each macro.
- Choose an app background image; setting is saved locally.
- Local settings and macros saved under `%APPDATA%\Katon`.

## Notes
- This is a Windows 10/11 x64 source package. The `.exe` is produced on your Windows PC by `build_windows.bat`; this ZIP does not contain a prebuilt EXE.
- Image background selection is saved; applying it as a full-window background is a next UI pass. Per-macro image selection is implemented.
- Mouse click injection is Windows-only. Test automation in a safe window first.


## Build a ready-to-run EXE with GitHub Actions
This workspace runs on Linux, and PyInstaller cannot produce a native Windows EXE here.
To build the actual Windows executable:
1. Create a new GitHub repository and upload the contents of this folder.
2. Open the repository's **Actions** tab.
3. Run **Build Katon Windows EXE** (or push to `main`).
4. Download the `Katon-Windows-EXE` artifact from the completed workflow run.
