# PyInstaller recipe for the fitskit Windows build. Run packaging\build_windows.ps1, or:
#   pyinstaller packaging/fitskit.spec --noconfirm
# It makes dist/fitskit/ with fitskit.exe (command line) and fitskit-gui.exe (window app).
import os

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

datas, binaries, hiddenimports = [], [], []
for pkg in ("astroscrappy", "astroalign", "photutils", "tkinterdnd2", "questionary"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h


def no_tests(name):
    return ".tests" not in name and ".test_" not in name


# astroquery is large: take only the astrometry.net part that fitskit uses
datas += copy_metadata("scipy")  # photutils reads scipy's version; without it the FWHM fit silently fails
datas += copy_metadata("astroquery")
datas += collect_data_files("astropy.samp") + collect_data_files("pyvo")  # their SAMP modules load an icon on import
hiddenimports += collect_submodules("astroquery.astrometry_net", filter=no_tests)
hiddenimports += ["astroquery.query", "astroquery.utils", "astroquery.exceptions"]
datas += collect_data_files("astroquery", excludes=["**/tests/**", "**/data/**"])
hiddenimports += collect_submodules("fitskit")
datas += collect_data_files("fitskit")  # the workshop notebooks, cheat sheet, slides and the app icon
hiddenimports += collect_submodules("skimage.transform") + collect_submodules("skimage.measure")
datas += collect_data_files("skimage", includes=["**/*.pyi"])  # scikit-image's lazy loader reads these

a = Analysis(
    ["launcher.py"],
    pathex=["../src"],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    excludes=["IPython", "jupyter", "notebook", "pytest", "PyQt5", "PyQt6", "PySide2",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtQuick",
              "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts"],
    noarchive=False,
)
pyz = PYZ(a.pure)
ICON = os.path.join(SPECPATH, "..", "src", "fitskit", "theme", "fitskit.ico")  # the star icon

cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="fitskit", console=True, upx=False, icon=ICON)
gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name="fitskit-gui", console=False, upx=False, icon=ICON)
coll = COLLECT(cli, gui, a.binaries, a.datas, name="fitskit", upx=False)
