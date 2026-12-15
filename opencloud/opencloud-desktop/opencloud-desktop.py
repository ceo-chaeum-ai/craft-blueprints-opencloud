import os
import re
import subprocess
from pathlib import Path

import info
import utils
from Blueprints.CraftPackageObject import CraftPackageObject
from Packager.AppxPackager import AppxPackager
from Packager.NullsoftInstallerPackager import NullsoftInstallerPackager


class subinfo(info.infoclass):
    def registerOptions(self):
        self.options.dynamic.registerOption("buildNumber", "")
        self.options.dynamic.registerOption("enableCrashReporter", False)
        self.options.dynamic.registerOption("enableAppImageUpdater", False)
        self.options.dynamic.registerOption("enableAutoUpdater", False)
        self.options.dynamic.registerOption("enableOpenVFS", False)
        self.options.dynamic.registerOption("forceAsserts", False)
        self.options.dynamic.registerOption("buildBeta", False)

    def setTargets(self):
        # Modified by ChaeumAI Inc. on 2026-11-16 and 2026-11-21: Chaeum Drive build (name, company, theme, description).
        self.svnTargets["main"] = "https://github.com/ceo-chaeum-ai/desktop.git|chaeum"
        self.defaultTarget = "main"

        self.description = "한채움드라이브"
        self.displayName = "한채움드라이브"
        self.webpage = "https://github.com/ceo-chaeum-ai/desktop"

    def setDependencies(self):
        self.buildDependencies["craft/craft-blueprints-opencloud"] = None
        self.buildDependencies["dev-utils/cmake"] = None
        self.buildDependencies["kde/frameworks/extra-cmake-modules"] = None

        self.runtimeDependencies["opencloud/libre-graph-api-cpp-qt-client"] = None
        self.runtimeDependencies["libs/zlib"] = None
        self.runtimeDependencies["libs/sqlite"] = None
        if CraftCore.compiler.platform.isWindows:
            self.runtimeDependencies["dev-utils/snoretoast"] = None

        self.runtimeDependencies["libs/qt/qtbase"] = None
        self.runtimeDependencies["libs/qt/qttranslations"] = None
        self.runtimeDependencies["libs/qt/qtsvg"] = None
        self.runtimeDependencies["libs/qt/qtimageformats"] = None
        self.runtimeDependencies["libs/qt/qtdeclarative"] = None
        if CraftCore.compiler.platform.isLinux:
            self.runtimeDependencies["libs/qt/qtwayland"] = None
            if self.options.dynamic.enableOpenVFS:
                self.runtimeDependencies["opencloud/openvfs"] = None

        self.runtimeDependencies["qt-libs/qtkeychain"] = None
        self.runtimeDependencies["libs/kdsingleapplication"] = None

        if self.options.dynamic.enableAutoUpdater:
            self.runtimeDependencies["libs/sparkle"] = None
            if self.options.dynamic.enableAppImageUpdater:
                self.runtimeDependencies["libs/libappimageupdate"] = None

        if self.options.dynamic.enableCrashReporter:
            self.runtimeDependencies["opencloud/libcrashreporter-qt"] = None
            self.buildDependencies["dev-utils/breakpad"] = None
            self.buildDependencies["dev-utils/symsorter"] = None

        # the Chaeum theme is always applied (admin/theme_patcher.py needs pillow)
        self.buildDependencies["python-modules/pillow"] = None


from Package.CMakePackageBase import *


class Package(CMakePackageBase):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.subinfo.options.fetch.checkoutSubmodules = True

        if self.subinfo.options.dynamic.enableCrashReporter:
            self.subinfo.options.configure.args += ["-DWITH_CRASHREPORTER=ON"]
        if self.subinfo.options.dynamic.enableAutoUpdater:
            self.subinfo.options.configure.args += ["-DWITH_AUTO_UPDATER=ON"]
        if self.subinfo.options.dynamic.enableAppImageUpdater:
            self.subinfo.options.configure.args += ["-DWITH_APPIMAGEUPDATER=ON"]
        if self.subinfo.options.dynamic.enableOpenVFS:
            self.subinfo.options.configure.args += ["-DVIRTUAL_FILE_SYSTEM_PLUGINS=off;cfapi;openvfs"]
        if self.subinfo.options.dynamic.forceAsserts:
            self.subinfo.options.configure.args += ["-DFORCE_ASSERTS=ON"]
        if self.subinfo.options.dynamic.buildNumber:
            self.subinfo.options.configure.args += [f"-DMIRALL_VERSION_BUILD={self.subinfo.options.dynamic.buildNumber}"]
        self.subinfo.options.configure.args += [f"-DBETA_CHANNEL_BUILD={self.subinfo.options.dynamic.buildBeta.asOnOff}"]

    @property
    def applicationExecutable(self):
        return "chaeumdrive"

    def buildNumber(self):
        if self.subinfo.options.dynamic.buildNumber:
            return self.subinfo.options.dynamic.buildNumber
        return super().buildNumber()

    def dumpSymbols(self) -> bool:
        dest = self.archiveDebugDir() / "symbols"
        utils.cleanDirectory(dest)
        allowError = None
        if CraftCore.compiler.platform.isWindows:
            skipDumpPattern = r"icu\d\d\.dll|asprintf-0\.dll"
            if CraftCore.compiler.platform.isWindows:
                for package in ["libs/runtime", "libs/d3dcompiler", "libs/gettext"]:
                    dbPackage = CraftCore.installdb.getInstalledPackages(CraftPackageObject.get(package))
                    if dbPackage:
                        files = dbPackage[0].getFiles()
                        skipDumpPattern += "|" + "|".join([re.escape(Path(x[0]).name) for x in files])
            allowError = re.compile(skipDumpPattern)
        else:
            # libs/qt6/qtbase installs .o files...
            # executing command: /drone/src/linux-64-gcc/dev-utils/bin/symsorter --compress --compress --output /drone/src/linux-64-gcc/build/opencloud/opencloud-client/archive-dbg/symbols /drone/src/linux-64-gcc/qml/Qt/test/controls/objects-RelWithDebInfo/QuickControlsTestUtilsPrivate_resources_1/.rcc/qrc_qmake_Qt_test_controls.cpp.o /drone/src/linux-64-gcc/qml/Qt/test/controls/objects-RelWithDebInfo/QuickControlsTestUtilsPrivate_resources_1/.rcc/qrc_qmake_Qt_test_controls.cpp.o.debug
            #
            # Sorting debug information files
            #
            # qrc_qmake_Qt_test_controls.cpp.o (rel, x86_64) -> /drone/src/linux-64-gcc/build/opencloud/opencloud-client/archive-dbg/symbols/00/0000e90000000000000000009f79900/executable
            #
            # error: failed to process file qrc_qmake_Qt_test_controls.cpp.o.debug
            #
            #   caused by failed to generate debug identifier
            allowError = re.compile(r".*\.o")

        for binaryFile in utils.filterDirectoryContent(
            self.archiveDir(), whitelist=lambda x, root: utils.isBinary(os.path.join(root, x)), blacklist=lambda x, root: True
        ):
            binaryFile = Path(binaryFile)
            # Assume all files are installed and the symbols are located next to the binary
            # TODO:
            installedBinary = CraftCore.standardDirs.craftRoot() / binaryFile.relative_to(self.archiveDir())
            if not installedBinary.exists():
                CraftCore.log.warning(f"{installedBinary} does not exist")
                return False

            if CraftCore.compiler.platform.isWindows:
                symbolFile = Path(f"{installedBinary}.pdb")
                if not symbolFile.exists():
                    pdb = utils.getPDBForBinary(installedBinary)
                    if pdb:
                        symbolFile = installedBinary.parent / utils.getPDBForBinary(installedBinary).name
            elif CraftCore.compiler.platform.isMacOS:
                debugInfoPath = installedBinary
                bundleDir = list(filter(lambda x: x.name.endswith(".framework") or x.name.endswith(".app"), debugInfoPath.parents))
                if bundleDir:
                    debugInfoPath = bundleDir[-1]
                debugInfoPath = Path(f"{debugInfoPath}.dSYM/Contents/Resources/DWARF/") / installedBinary.name
                if debugInfoPath.exists():
                    symbolFile = debugInfoPath
            elif CraftCore.compiler.platform.isUnix:
                symbolFile = Path(f"{installedBinary}.debug")

            if not symbolFile.exists():
                if allowError and allowError.match(binaryFile.name):
                    # ignore errors in files matching allowError
                    continue
                CraftCore.log.warning(f"{symbolFile} does not exist")
                return False
            if not utils.system(["symsorter", "--compress", "--compress", "--output", dest, installedBinary, symbolFile]):
                if allowError and allowError.match(binaryFile.name):
                    # ignore errors in files matching allowError
                    CraftCore.log.warning(f"Ignoring error for {binaryFile.name}")
                    continue
                return False
        return True

    def openCloudVersion(self, withSuffix: bool = True) -> str:
        versionFile = self.sourceDir() / "VERSION.cmake"
        if not versionFile.exists():
            CraftCore.log.warning(f"Failed to find {versionFile}")
            return None

        print_var_script = os.path.join(self.blueprintDir(), "print-var.cmake")

        def get_var(name) -> str:
            command = ["cmake", f"-DTARGET_SCRIPT={os.path.basename(versionFile)}", f"-DTARGET_VAR={name}"]

            if self.subinfo.options.dynamic.buildNumber:
                command.append(f"-DMIRALL_VERSION_BUILD={self.subinfo.options.dynamic.buildNumber}")

            if not withSuffix:
                command += ["-DMIRALL_VERSION_SUFFIX="]

            command += ["-P", print_var_script]
            value = subprocess.check_output(
                command,
                cwd=os.path.dirname(versionFile),
                # make sure this call returns str instead of bytes
                universal_newlines=True,
            )
            value = value.strip()
            assert value, f"{name} empty"
            return value

        version_str = get_var("MIRALL_VERSION_STRING")
        return version_str

    def _unicodeNsisScript(self):
        # Modified by ChaeumAI Inc. on 2026-11-16: Craft's NSIS template has no "Unicode true",
        # so the Korean product name was shown as mojibake and broke the uninstaller's PowerShell quoting.
        # 2026-11-18: use our own Korean template next to this blueprint (chaeum-installer.nsi, made from Craft's template)
        # with side and header images and a Korean copy of process.nsh (chaeum-process.nsh).
        import Packager.NullsoftInstallerPackager as nsisModule
        craftNsis = Path(nsisModule.__file__).parent / "Nsis"
        here = Path(self.blueprintDir())
        self.defines["nsis_include"] = f"!addincludedir {here}\n!addincludedir {craftNsis}"
        self.defines["chaeum_side_bitmap"] = str(here / "chaeum-installer-side.bmp")
        self.defines["chaeum_header_bitmap"] = str(here / "chaeum-installer-header.bmp")
        return here / "chaeum-installer.nsi"

    def _appxKoreanResource(self):
        # Modified by ChaeumAI Inc. on 2026-11-18: Craft's AppxManifest.xml declares only en-us.
        # Chaeum Drive is a Korean app, so declare ko-kr first (the package's default language) and keep en-us.
        # This edits the template of the Craft checkout on the CI runner only.
        import Packager.AppxPackager as appxModule
        manifest = Path(appxModule.__file__).parent / "AppxManifest.xml"
        text = manifest.read_text(encoding="utf-8")
        if 'Language="ko-kr"' not in text:
            old = '<Resource Language="en-us" />'
            if old not in text:
                CraftCore.log.error(f"{manifest}: {old} not found")
                return False
            manifest.write_text(text.replace(old, '<Resource Language="ko-kr" />\n    ' + old), encoding="utf-8")
        return True

    def _appxResourcesPri(self):
        # Modified by ChaeumAI Inc. on 2026-11-30: the theme patcher writes unplated target-size variants of the
        # 44x44 logo, but Windows only picks them through resources.pri, which Craft does not create.
        # Index just the logos (a copy of Assets) so the package's binaries stay out of the index.
        import shutil

        makepri = CraftCore.cache.findApplication("makepri")
        if not makepri:
            makeappx = CraftCore.cache.findApplication("makeappx")
            if makeappx and (Path(makeappx).parent / "makepri.exe").exists():
                makepri = Path(makeappx).parent / "makepri.exe"
        if not makepri:
            CraftCore.log.error("makepri not found")
            return False
        work = Path(self.workDir()) / "chaeum-pri"
        if work.exists():
            shutil.rmtree(work)
        assets = work / "project/Assets"
        assets.mkdir(parents=True)
        for icon in (Path(self.archiveDir()) / "OpenCloudAssets").glob("*-opencloud-icon-ms*.png"):
            shutil.copy2(icon, assets / icon.name)
        config = work / "priconfig.xml"
        if not utils.system([makepri, "createconfig", "/cf", config, "/dq", "ko-KR", "/pv", "10.0.0", "/o"]):
            return False
        # one resources.pri, no per-scale split files (this is a single package, not a bundle)
        text = config.read_text(encoding="utf-8")
        config.write_text(re.sub(r"<packaging>.*?</packaging>", "", text, flags=re.S), encoding="utf-8")
        out = Path(self.archiveDir()) / "resources.pri"
        return utils.system(
            [makepri, "new", "/pr", work / "project", "/cf", config, "/in", self.defines["appx_identity_name"], "/of", out, "/o"]
        )

    def createPackage(self):
        if isinstance(self, NullsoftInstallerPackager):
            self.scriptname = self._unicodeNsisScript()
        self.blacklist_file.append(os.path.join(self.blueprintDir(), "blacklist.txt"))
        self.defines["appname"] = "ChaeumDrive"
        self.defines["desktopFile"] = self.applicationExecutable
        self.defines["appimage_native_package_name"] = f'{self.applicationExecutable.lower().replace("_", "-")}-desktop'
        self.defines["apppath"] = "Applications/KDE/" + self.defines["appname"] + ".app"
        self.defines["company"] = "ChaeumAI Inc."

        exePath = Path(f"{self.applicationExecutable}{CraftCore.compiler.platform.executableSuffix}")
        if isinstance(self, (NullsoftInstallerPackager, AppxPackager)):
            exePath = Path(f"bin/{exePath}")
        if isinstance(self, NullsoftInstallerPackager):
            self.defines["chaeum_exe"] = str(exePath).replace("/", "\\")
        self.defines["shortcuts"] = [
            {
                "name": self.subinfo.displayName,
                "target": str(exePath),
                "description": self.subinfo.description,
                "appId": "com.chaeumai.drive",
            }
        ]
        self.defines["icon"] = self.buildDir() / "src/gui/opencloud.ico"
        self.defines["pkgproj"] = self.archiveDir() / "OpenCloudAssets/macosx.pkgproj"
        if CraftPackageObject.get("dev-utils/linuxdeploy-plugin-native-packages").isInstalled:
            self.defines["appimage_extra_output"] = ["native_packages"]
        ver = self.openCloudVersion()
        if ver:
            if isinstance(self, (AppxPackager)):
                # The Microsoft Store requires a version number in the format of X.Y.0.0
                # so we skip the suffix
                self.defines["version"] = self.openCloudVersion(False)
                # Modified by ChaeumAI Inc. on 2026-11-18: Microsoft Store identity reserved in Partner Center
                # (Store ID 9NPF2R9QVF8S). The publisher id is Packager/AppxPublisherId in desktop/.craft.ini.
                # PublisherDisplayName must match the Partner Center publisher display name exactly.
                self.defines["company"] = "(주)채움AI"
                self.defines["name"] = "ChaeumDrive"
                self.defines["appx_identity_name"] = "5A19792A.13685198CDF50"
                if not self._appxKoreanResource():
                    return False
                self.defines["icon_png_44"] = self.archiveDir() / "OpenCloudAssets/44-opencloud-icon-ms.png"
                self.defines["icon_png"] = self.archiveDir() / "OpenCloudAssets/150-opencloud-icon-ms.png"
                # this one would also require us to set a 310x150 icon
                # self.defines["icon_png_310x310"] = self.sourceDir() / "src/resources/theme/colored/310-opencloud-icon-ms.png"
                cmdPath = exePath.parent / f"{exePath.stem}cmd.exe"
                self.defines["alias_executable"] = str(cmdPath)
                self.defines["alias"] = cmdPath.name
                # autostart
                self.defines["startup_task"] = str(exePath)


                self.defines["additional_xmlns"] = """xmlns:desktop3="http://schemas.microsoft.com/appx/manifest/desktop/windows10/3"\n"""
                # the clsid must match OC_EXPLORER_COMMAND_CLSID_STRING in shell_integration/windows/explorercommandids.h
                explorerCommandClsid = "850FD5BE-2D56-4653-9DD7-C6F5DF8143B3"
                self.defines["extensions"] = f"""
<desktop3:Extension Category="windows.cloudFiles">
  <desktop3:CloudFiles>
    <!-- the schema requires the handlers once CloudFilesContextMenus is present,
         without a Clsid Explorer ignores the sync roots of the package, the null clsid disables them -->
    <desktop3:CustomStateHandler Clsid="00000000-0000-0000-0000-000000000000" />
    <desktop3:ThumbnailProviderHandler Clsid="00000000-0000-0000-0000-000000000000" />
    <desktop3:ExtendedPropertyHandler Clsid="00000000-0000-0000-0000-000000000000" />
    <desktop3:BannersHandler Clsid="00000000-0000-0000-0000-000000000000" />
    <desktop3:CloudFilesContextMenus>
      <desktop3:Verb Id="OpenCloud" Clsid="{explorerCommandClsid}" />
    </desktop3:CloudFilesContextMenus>
  </desktop3:CloudFiles>
</desktop3:Extension>
<com:Extension Category="windows.comServer">
  <com:ComServer>
    <com:SurrogateServer DisplayName="ChaeumDrive Explorer integration">
      <com:Class Id="{explorerCommandClsid}" Path="bin\\OpenCloudExplorerCommand.dll" ThreadingModel="STA" />
    </com:SurrogateServer>
  </com:ComServer>
</com:Extension>
"""
            else:
                self.defines["version"] = ver
        # the filter is executed before the files are patched so the name is always opencloud
        self.addExecutableFilter(r"(bin|libexec)/(?!(opencloud|snoretoast|openvfsfuse)).*")
        # always keep our assets, regardless of any blacklist
        self.addWhitelistFilter(lambda fileName, root: utils.regexFileFilter(fileName, root, [re.compile(r"^OpenCloudAssets/")]))
        self.ignoredPackages += ["binary/mysql"]
        if not CraftCore.compiler.platform.isLinux:
            self.ignoredPackages += ["libs/dbus"]
        return super().createPackage()

    def preArchiveMove(self):
        if self.subinfo.options.dynamic.enableCrashReporter:
            if not self.dumpSymbols():
                return False
        return super().preArchiveMove()

    def preArchive(self):
        theme = "beta.json" if self.subinfo.options.dynamic.buildBeta else "chaeum.json"
        if not utils.system(["python3", self.sourceDir() / "admin/theme_patcher.py", self.archiveDir(), self.sourceDir() / theme]):
            return False
        # Modified by ChaeumAI Inc. on 2026-11-21: ship the GPL text, the list of our changes and the
        # third-party license notices with every package (GPL-2.0 section 1, LGPL/MIT/BSD notices).
        licenses = Path(self.archiveDir()) / "licenses"
        licenses.mkdir(parents=True, exist_ok=True)
        src = Path(self.sourceDir())
        for name in ["COPYING", "CHAEUM-CHANGES.md"]:
            if not utils.copyFile(src / name, licenses / name, linkOnly=False):
                return False
        notices = src / "admin/chaeum/licenses"
        if notices.is_dir():
            for f in notices.iterdir():
                if f.is_file() and not utils.copyFile(f, licenses / f.name, linkOnly=False):
                    return False
        if isinstance(self, AppxPackager) and not self._appxResourcesPri():
            return False
        return super().preArchive()
