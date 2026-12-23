"""Single-file Windows GUI. Run from build.ps1 with the pinned PyInstaller."""
from pathlib import Path
from runpy import run_path

from PyInstaller.utils.win32 import versioninfo as vi

root = Path(SPECPATH).parent
metadata = run_path(str(root / "provider_switcher" / "__init__.py"))
name = metadata["APP_NAME"]
version = metadata["__version__"]
version_tuple = (*map(int, version.split(".")), 0)
version_info = vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=version_tuple, prodvers=version_tuple),
    kids=[
        vi.StringFileInfo([vi.StringTable("080404B0", [
            vi.StringStruct("FileDescription", name),
            vi.StringStruct("ProductName", name),
            vi.StringStruct("OriginalFilename", name + ".exe"),
            vi.StringStruct("FileVersion", version),
            vi.StringStruct("ProductVersion", version),
        ])]),
        vi.VarFileInfo([vi.VarStruct("Translation", [0x0804, 1200])]),
    ],
)
assets = root / "provider_switcher" / "assets"
a = Analysis(
    [str(root / "gui_main.py")],
    datas=[(str(assets / "app-icon.ico"), "provider_switcher/assets")],
)

# This raster QWidget app uses the Windows platform input method. Qt's optional
# virtual keyboard pulls in Quick/QML, and the PDF image plugin pulls in QtPdf.
# Keep qwindows, the native IME, and all other PyInstaller dependencies.
unused = {
    "plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll",
    "plugins/imageformats/qpdf.dll",
    "qt6pdf.dll", "qt6virtualkeyboard.dll", "qt6quick.dll",
    "qt6qml.dll", "qt6qmlmeta.dll", "qt6qmlmodels.dll", "qt6qmlworkerscript.dll",
    "qt6opengl.dll", "opengl32sw.dll",
}
skip = {"pyside6/" + name for name in unused}
a.binaries = [entry for entry in a.binaries if Path(entry[0]).as_posix().lower() not in skip]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name=name, version=version_info, console=False, icon=str(assets / "app-icon.ico"),
)
