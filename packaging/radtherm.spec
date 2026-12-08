# PyInstaller spec: one-folder build dist/RADTHERM/ with two executables sharing _internal/:
#   RADTHERM.exe  windowed GUI   (radtherm.app:main; --self-test for the build check)
#   radtherm-cli.exe  console CLI (radtherm.cli:main); not "radtherm.exe": Windows names are
#                     case-insensitive and would collide with RADTHERM.exe
# Build:  pyinstaller --noconfirm --clean packaging/radtherm.spec   (or scripts/build_release.py)
# Every hidden import / collection below is exercised by `RADTHERM.exe --self-test`.
# ruff: noqa
# type: ignore

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "src"))
from radtherm.version import __version__  # noqa: E402

ICON = str(ROOT / "packaging" / "assets" / "radtherm.ico")
COMPANY = "RADTHERM Group 3, Shaggar Institute of Technology"
DESCRIPTION = "RADTHERM - educational PWR fuel-channel and power-plant thermal-hydraulics"

datas = [
    (str(ROOT / "configs"), "configs"),
    (str(ROOT / "src" / "radtherm" / "interface" / "resources"), "radtherm/interface/resources"),
    (str(ROOT / "LICENSE"), "."),
]
datas += collect_data_files("pyvista")
datas += collect_data_files("imageio_ffmpeg", includes=["binaries/*"])
# Power Plant add-on (v2.0): Panda3D loads its display module (pandagl) and Config.prc at run
# time; simplepbr reads its GLSL shaders from package data.
datas += collect_data_files("panda3d")
datas += collect_data_files("simplepbr")
binaries = collect_dynamic_libs("panda3d")

hiddenimports = [
    # VTK modules PyVista / pyvistaqt load lazily (rendering, interaction, fonts, image IO).
    "vtkmodules.vtkRenderingOpenGL2",
    "vtkmodules.vtkRenderingFreeType",
    "vtkmodules.vtkRenderingContextOpenGL2",
    "vtkmodules.vtkRenderingVolumeOpenGL2",
    "vtkmodules.vtkRenderingAnnotation",
    "vtkmodules.vtkRenderingLabel",
    "vtkmodules.vtkInteractionStyle",
    "vtkmodules.vtkInteractionWidgets",
    "vtkmodules.vtkIOImage",
    "vtkmodules.vtkIOExport",
    "vtkmodules.vtkFiltersSources",
    "vtkmodules.vtkFiltersGeneral",
    "vtkmodules.vtkFiltersModeling",
    "vtkmodules.vtkFiltersTexture",
    "vtkmodules.vtkImagingCore",
    "vtkmodules.vtkCommonColor",
    "vtkmodules.qt.QVTKRenderWindowInteractor",
    "pyvistaqt",
    # matplotlib backends used by the GUI and the exports
    "matplotlib.backends.backend_qtagg",
    "matplotlib.backends.backend_agg",
    "matplotlib.backends.backend_pdf",
    # Excel and MP4 writers, per-user folders
    "openpyxl",
    "imageio.plugins.ffmpeg",
    "imageio_ffmpeg",
    "platformdirs.windows",
    "scipy.sparse.linalg",
    "scipy.special",
    # splash screen icon
    "PySide6.QtSvg",
]
hiddenimports += collect_submodules("radtherm")
# Power Plant add-on: Panda3D (direct = ShowBase / task manager), simplepbr, glTF loader, trends
hiddenimports += collect_submodules("panda3d")
hiddenimports += collect_submodules("direct")
hiddenimports += collect_submodules("simplepbr")
hiddenimports += collect_submodules("gltf")
hiddenimports += collect_submodules("pyqtgraph")

excludes = [
    "tkinter",
    "pytest",
    "hypothesis",
    "IPython",
    "jupyter",
    "notebook",
    "CoolProp",
    # mypy is a dev tool; if bundled, pyvista's find_spec("mypy") succeeds and its plugin import
    # then fails on mypy's compiled helper module (seen in the first frozen build).
    "mypy",
    "mypyc",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtQuick",
    "PySide6.QtQml",
    "PySide6.Qt3DCore",
    "PySide6.QtMultimedia",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtBluetooth",
    "PySide6.QtPositioning",
    "PySide6.QtLocation",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
]

version_tuple = tuple(int(p) for p in __version__.split(".")) + (0,)
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=version_tuple, prodvers=version_tuple),
    kids=[
        StringFileInfo(
            [
                StringTable(
                    "040904B0",
                    [
                        StringStruct("CompanyName", COMPANY),
                        StringStruct("FileDescription", DESCRIPTION),
                        StringStruct("FileVersion", __version__),
                        StringStruct("ProductName", "RADTHERM"),
                        StringStruct("ProductVersion", __version__),
                        StringStruct("LegalCopyright", "MIT License"),
                    ],
                )
            ]
        ),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)


def analysis(script):
    return Analysis(
        [str(ROOT / "packaging" / script)],
        pathex=[str(ROOT / "src")],
        binaries=binaries,
        datas=datas,
        hiddenimports=hiddenimports,
        excludes=excludes,
        noarchive=False,
    )


gui = analysis("entry_gui.py")
cli = analysis("entry_cli.py")


def executable(a, name, console):
    return EXE(
        PYZ(a.pure),
        a.scripts,
        [],
        exclude_binaries=True,
        name=name,
        console=console,
        icon=ICON,
        version=version_info,
        upx=False,
    )


coll = COLLECT(
    executable(gui, "RADTHERM", console=False),
    gui.binaries,
    gui.datas,
    executable(cli, "radtherm-cli", console=True),
    cli.binaries,
    cli.datas,
    upx=False,
    name="RADTHERM",
)
