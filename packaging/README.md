# Packaging

Produces a Windows `.exe` and an installer. Everything here is optional — STC
runs from source with `python main.py` and always will.

## Build

```powershell
pip install pyinstaller
powershell -ExecutionPolicy Bypass -File packaging\build.ps1            # exe only
powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Installer # exe + setup.exe
```

Run from the repository root. The script runs the test suite first, cleans
`build/` and `dist/`, invokes PyInstaller, then checks that the three data trees
the application reads at runtime actually made it into the bundle.

| Output | What | Size |
|---|---|---|
| `dist\Smart Titan Controls\` | The application directory | 171 MB |
| `dist\Smart Titan Controls\SmartTitanControls.exe` | The executable | 2.8 MB |
| `dist\installer\SmartTitanControls-<version>-setup.exe` | The installer | 44 MB |

Verified on Windows 11 with PyInstaller 6.22 and Inno Setup 6.7: the build
runs, the installer installs per-user without elevation, both shortcuts appear,
the uninstall entry is registered, the installed copy starts, and uninstalling
removes the application and both shortcuts while leaving user data in place.
Packaged startup is **~1.1 s** to interactive, at ~80 MB resident.

## The files

| File | Purpose |
|---|---|
| `stc.spec` | PyInstaller spec: what to bundle, what to exclude, and why |
| `version_info.txt` | Windows version resource embedded in the `.exe` |
| `installer.iss` | Inno Setup 6 script: install, shortcuts, uninstaller |
| `build.ps1` | The whole pipeline, with verification |

## Decisions worth knowing

**One directory, not one file.** A one-file build unpacks the entire bundle to a
temporary directory on every launch. At roughly 200 MB that is several seconds
per start on the baseline machine — paid every time, to save a single visible
folder.

**Bundled content lives in `_internal\`.** PyInstaller 6 puts data there and
points `sys._MEIPASS` at it. `stc.core.paths.install_root()` follows
`_MEIPASS`, which is what lets the packaged build find its QML, fonts and
migrations. `tests/test_packaging.py` pins that behaviour.

**The optional extras are not shipped.** `llama-cpp-python` and `vosk` are
excluded from the bundle: together they would add hundreds of megabytes for
features most users never switch on. A packaged STC picks them up if they are
installed into the same environment, and runs on the deterministic command path
if they are not — exactly as a source build does.

**Data lives in `%LOCALAPPDATA%\SmartTitanControls`,** never in the install
directory, because Program Files is not user-writable. The uninstaller offers to
delete it and defaults to keeping it.

**Qt's payload is pruned explicitly.** The `excludes` list only stops *Python*
modules being imported; PySide6's PyInstaller hook separately collects Qt's own
DLLs, QML plugins and translations, and collects almost all of them. Left alone
that ships `Qt6WebEngineCore.dll` — a complete Chromium, 196 MB — inside an
application whose defining constraint is that it is not a web app. The spec
filters the collected tables by path fragment, which takes the bundle from
418 MB to 171 MB.

`opengl32sw.dll` (20 MB) is deliberately kept: it is the software OpenGL
fallback, and the baseline machine is an Intel HD 520 whose older drivers are
exactly what it exists for.

**A frozen build reports `environment=production`** in its log header, derived
from `is_frozen()` rather than from a build flag anyone could forget to set.

**No UPX, no code signing.** UPX-compressing Qt's DLLs is a reliable way to
attract antivirus false positives. Signing needs a certificate this project does
not have; without one, SmartScreen will warn on first run of the installer —
this is the one remaining rough edge in the install experience.
