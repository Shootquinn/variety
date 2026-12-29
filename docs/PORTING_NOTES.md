# Porting notes for Variety on Windows

Variety runs on Windows 11 through a core with no user-interface toolkit and a platform layer between that core and Windows. The Qt shell gives the user interface, and it uses the core through the interface `EngineFacade` and Windows through the interface `Platform`.

The tests ran on a development computer with Windows 11 Pro, build 26300.

The notes are for a maintainer or an upstream reviewer who knows Variety on Linux. Upstream Variety is the commit `07dab4c` of the upstream repository.

The notes give the architecture, the Windows decisions, the build, the dependencies, the upstream adoption path and the differences that a user sees. The last section also gives the conditions in the Qt shell code and its tests that a user does not see.

## Architecture

The Windows version has 3 layers, which are a core with no toolkit, a platform layer and a Qt shell. The core is in `variety/core/`, the platform layer is in `variety/platform/`, and the Qt shell is in `variety/qt/`.

No module of the core imports `gi`, `dbus`, `cairo`, `PySide6` or `shiboken6`, and a test fails when a module adds one of them.

The start code in `variety/host.py` gives the core a `Scheduler`, a `UIPort` and a `Platform`. The Qt shell implements `UIPort`. The start code gives the Qt shell the engine as an `EngineFacade` and the `Platform`. The class `VarietyEngine` implements `EngineFacade` and gets the `Scheduler`, the `UIPort` and the `Platform` through its constructor.

The platform layer has 2 backends, and `get_platform()` selects 1 of them at start from `VARIETY_PLATFORM`. The value `fake` selects `FakePlatform`, and the value `windows` selects `WindowsPlatform`. On Windows, `get_platform()` also selects `WindowsPlatform` when `VARIETY_PLATFORM` has no value.

Variety has no Linux backend, and `get_platform()` raises `PlatformUnsupported` when `VARIETY_PLATFORM` has no value and `sys.platform` is not `win32`. Thus, the core split does not start on Linux when `VARIETY_PLATFORM` has no value, and no test ran it on Linux. A possible Linux backend is a `LegacyScriptsPlatform` that runs the upstream scripts, and there is no code for it.

The GTK modules left the branch in commit `a704c80`, and `variety.main` starts Variety with the Qt shell. The `pyproject.toml` of the Windows version does not contain `pycairo`, `pygobject` or `dbus-python`.

The interface `UIPort` has 15 members, `EngineFacade` has 51 members and `Platform` has 21 members. The method `EngineFacade.create_autostart_entry` stays on the facade, but the Qt shell does not call it, and only the engine calls it.

## Platform interface

Each backend implements the 21 members of the abstract class `Platform`.

| Member | Function | Capabilities |
|---|---|---|
| `set_wallpaper` | runs the `set_wallpaper` hook, and then sets the wallpaper | none |
| `get_wallpaper` | gives the wallpaper path from the `get_wallpaper` hook or from Windows | none |
| `set_lock_screen` | runs the `set_lock_screen` hook, and then sets the lock screen | `lock_screen` |
| `resolve_hook` | finds the hook file for a hook name | none |
| `run_hook` | runs a hook file and gives its exit code and its output | none |
| `acquire_instance` | gets the single-instance lock of a profile | none |
| `ipc_serve` | receives the commands of other Variety starts for a profile | none |
| `ipc_send` | sends a command line to the instance of a profile | none |
| `get_autostart` | tells if Variety starts at sign-in | none |
| `set_autostart` | sets or removes the start at sign-in | none |
| `open_path` | opens a file or a folder with the program for its type | none |
| `open_url` | opens an `http` or `https` URL in the default browser | none |
| `edit_file` | opens a file in an editor and waits until the editor stops | none |
| `trash` | moves a file to the trash | `trash` |
| `known_folders` | gives the configuration, cache, Pictures, system wallpaper and profile folders | none |
| `tool_path` | gives the path of an external tool, for example `magick` | `slideshow` and `fortune` come from this lookup |
| `subprocess_kwargs` | gives the arguments for each process that the core starts | none |
| `display_geometry` | gives the display geometry in physical pixels | none |
| `find_font_file` | finds the font file for a font name, weight and style | none |
| `text_scale` | gives the value of the Windows "Text size" | none |
| `capabilities` | gives the capabilities record of the backend | none |

A capabilities record gives the optional functions that a backend has. The record has the fields `lock_screen`, `slideshow`, `fortune` and `trash`.

The hook precedence rule is in the base class only, and thus each backend applies the same rule. The `set_wallpaper` hook runs first with the upstream arguments `path`, `auto`, `original` and `mode`. Then the backend applies the wallpaper after each exit code other than 3 and after a timeout of the hook. A hook that gives exit code 3 stops the backend apply, and this exit code is new in the Windows version. A `get_wallpaper` hook sets the result when it gives exit code 0 and also gives text on its standard output. The `set_lock_screen` hook follows the rule of the `set_wallpaper` hook when `lock_screen` is `True`.

## Display modes

The platform layer maps each Variety display mode to a Windows wallpaper style.

The backend writes `WallpaperStyle` and `TileWallpaper` as REG_SZ values in `HKCU\Control Panel\Desktop` before it sets the wallpaper. The Fill, Fit, Stretch, Center and Tile values come from the Microsoft Learn page "Theme File Format".

The backend sets the wallpaper with `SystemParametersInfoW` and `SPI_SETDESKWALLPAPER`. The function gets the flags `SPIF_UPDATEINIFILE` and `SPIF_SENDCHANGE`.

| Variety mode | Windows style | `WallpaperStyle` | `TileWallpaper` | Source |
|---|---|---|---|---|
| `zoom` | Fill | 10 | 0 | Microsoft Learn "Theme File Format" |
| `scaled` | Fit | 6 | 0 | Microsoft Learn "Theme File Format" |
| `stretched` | Stretch | 2 | 0 | Microsoft Learn "Theme File Format" |
| `centered` | Center | 0 | 0 | Microsoft Learn "Theme File Format" |
| `wallpaper` | Tile | 0 | 1 | Microsoft Learn "Theme File Format" |
| `spanned` | Span | 22 | 0 | 22 read from the host key after Span was selected in Settings. No Microsoft page gives 22. The test is a registry read-back only, and the wallpaper on 2 monitors is a manual check. |
| `os` | the style that Windows has at that time | not written | not written | none |

One wallpaper path applies to all monitors, and Variety does not set a different wallpaper on each monitor. A [manual check](WINDOWS_MANUAL_TESTS.md#high-dpi-and-two-monitors) tests that `spanned` fills 2 monitors as 1 image. The registry test of the `spanned` row ran on a test computer with 1 monitor.

A live test changes the Windows desktop, and its wrapper records the desktop before the test and sets it again after the test. The wrapper does not start when `BackgroundType` is not 0. A value that is not 0 shows a slideshow or a Spotlight desktop. The wrapper does not give this back when it sets the picture path again.

`reload_config` schedules `refresh_wallpaper` at each start, and Variety sets the wallpaper, the same as upstream.

## Lock screen

The Windows version has no lock-screen function. No test set the lock screen, because a change to the Spotlight lock screen cannot be fully removed.

`WindowsPlatform.capabilities()` gives `lock_screen=False`.

Only a user `set_lock_screen` hook runs when `lock_screen` is `False`. The method `set_lock_screen` makes no change and gives `False` when there is no hook.

Preferences does not show the lock-screen box on Windows, but a hook runs when `change_lock_screen = True` is in `variety.conf`.

## IPC

A named mutex keeps 1 Variety instance for each profile in a user session, and a named pipe sends commands to that instance. The mutex name is `Local\Variety-<sid>-<pid>`, and the pipe name is `\\.\pipe\variety-<sid>-<pid>`. The `<pid>` part is not the number of a process. It is the first 16 hexadecimal digits of the SHA-256 of the normalized profile path.

The pipe uses `multiprocessing.connection` through `AF_PIPE` with a random authentication key. The key has 32 bytes, and it is in the file `ipc.key` in the cache folder.

A request is a list of strings, and the client tries again at intervals of 100 ms for a maximum of 5 s. After 5 s, the client reports that no instance runs.

The authentication key is the security gate of the pipe, because the default access control list (DACL) of the pipe gives read access to Everyone. The first pipe handle has `FILE_FLAG_FIRST_PIPE_INSTANCE`, and thus a different process cannot make the pipe first. A process of the same user in the same session can get the mutex name first, and Variety accepts this risk.

A `--quit` command that comes while the first-run Welcome and Privacy Notice dialogs are open goes to the log, and Variety does not stop.

## Notifications

Variety shows each notification with `QSystemTrayIcon.showMessage`, from 1 call site.

Windows shows the notification text on the screen, and 2 scripted runs read 7 of a total of 9 notifications. Each run did not read 1 notification, and these 2 notifications were of different types.

A notification shows when the tray icon option is "None", and Variety shows a temporary tray icon in the notification area for approximately 6 s. The 6 s are the 5 s time of the message and a margin of 1 s.

Variety keeps a maximum of 8 notifications that come before the first tray refresh and shows them at that refresh. Variety removes the first notification from the list and writes its title to the log when the list has 8 notifications and 1 more comes.

## Autostart and shell actions

A `Run` registry value replaces the autostart desktop entry, and Windows shell calls replace `xdg-open`, `gedit` and `Gio.File.trash`. Autostart writes 1 REG_SZ value in `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. The name of the value is `Variety` for the default profile.

In the installed build, which is the PyInstaller program that the installer ships, the `Run` value names `Variety.exe` in the program folder. The value is the same when `variety-cli.exe` started Variety. Variety refuses data of more than 260 characters in the value.

In a source run, the `Run` value starts `pythonw.exe` with `-m variety`. This value starts Variety at sign-in if that interpreter can import `variety` (after `pip install -e .`). If not, Variety does not start.

`open_path` opens a file or a folder with `os.startfile`, and `open_url` opens only `http` and `https` URLs. A URL with a different scheme raises `ValueError`.

Trash moves a file to the Recycle Bin with `SHFileOperationW`. The function uses `FO_DELETE` with `FOF_ALLOWUNDO`. The values of these flags come from the Wine file `shellapi.h`. A test on Windows moved a file to the Recycle Bin with this call.

Edit config starts `notepad.exe` and waits until it closes. No script tested if Variety waits for the Store version of Notepad. Edit config also shows a notice in a message box. The message box does not stop Edit config, and thus Notepad opens while the message box is open.

## Paths

Windows known folders replace the XDG folders of Linux, and file names obey the Windows rules for names and length. The configuration is in `%APPDATA%\variety`, and the cache is in `%LOCALAPPDATA%\variety`. Named profiles are in `%APPDATA%\variety-profiles`.

`%WINDIR%\Web\Wallpaper` replaces `/usr/share/backgrounds`, and `FOLDERID_Pictures` gives the Pictures folder.

The `%APPDATA%` and `%LOCALAPPDATA%` folders come from their environment variables, then from `SHGetKnownFolderPath`, then from the home folder. Each fallback writes 1 warning to the log, and the lookup does not stop with an error.

The file-name sanitizer keeps the upstream character set and adds rules for Windows names. It removes dots and spaces at the end of a name. It adds `_` before a reserved device name, for example `CON` or `com1.jpg`.

A path has a maximum of 259 characters and a folder has a maximum of 248 characters when long paths are off. The function `fit_filename` makes the stem shorter and keeps the extension. A download folder longer than 248 characters causes `ValueError` in `Downloader._local_filepath`.

Variety changes a file URL that names the local host to a local path with `url2pathname` of Python 3.14. On Windows, `url2pathname` changes a file URL that names a different host to a UNC path.

Profile paths keep the upstream `/` at the end, and thus `${profile}` paths mix the 2 separators. The Win32 path functions accept the mixed separators. A relative `--profile` path gives the same mixture of separators.

`collapseuser` replaces the home folder at the start of a path with `~` and accepts the 2 separators. It also accepts a home folder at the root of a drive.

A metadata write tries its last replace again a maximum of 10 times, 0.1 s apart, while a different process holds the file. Variety renames `.partial` files with no retry, because in 2 test runs no process held a `.partial` file when Variety renamed it. The numbers 10 and 0.1 s are the values `_REPLACE_TRIES` and `_REPLACE_WAIT` in the code.

## Hook scripts

A hook is a `.bat`, `.cmd`, `.ps1` or `.py` file, and `cmd.exe`, `powershell.exe` or a Python interpreter runs it. Variety tries the extensions in that sequence and uses the first file that it finds. A file with no extension is not a hook.

A hook gets the 4 upstream arguments and 4 environment variables. The variables are `VARIETY_WALLPAPER`, `VARIETY_AUTO`, `VARIETY_ORIGINAL` and `VARIETY_DISPLAY_MODE`.

A `.py` hook in the installed build runs with `py.exe` or `python.exe` from the `PATH`. Variety does not run the hook and writes a warning when the `PATH` has no `py.exe` and no `python.exe`.

A `.ps1` hook runs with `-ExecutionPolicy Bypass`, and a failure writes the effective policy list to the log.

A hook stops after 10 s, and `taskkill /F /T` ends the process tree of the hook.

## Imaging

The platform layer finds the display geometry, `magick` and the font files, and Win32 calls give the geometry in physical pixels. The geometry comes from `EnumDisplayMonitors` and `GetMonitorInfoW` with per-monitor DPI awareness version 2. Variety does not use `QScreen` for the geometry, because `QScreen` gives pixels that are not physical.

Variety finds the first `magick.exe` on the `PATH` and uses it when it is not in `System32`. In other conditions, Variety uses the bundled ImageMagick. Variety does not use a tool with the name `convert`, because `System32\convert.exe` is the Windows tool that changes a FAT disk to NTFS.

Font files come from the `Fonts` registry value lists of HKCU and then of HKLM. The names `serif`, `sans` and `monospace` go to Times New Roman, Segoe UI and Consolas.

Plugin subprocesses and `magick` start with `CREATE_NO_WINDOW`, and thus no console window opens. The plugin subprocesses are the `FortuneSource` and `CustomUnixCommand` quote sources.

## Quote rendering

A Pillow renderer replaces PangoCairo, and a quote test compares its renders with reference images. The renderer follows the upstream layout. The font size in pixels is `round(points * 96 / 72)`, and 96 is the default resolution of PangoCairo.

The reference images are renders of the Windows version, frozen after a visual inspection. Renders of upstream PangoCairo were not available.

The quote test counts a pixel as different when its largest channel delta is more than 32. The test passes when not more than 0.002103 of the pixels are different.

## Build and freeze

The build uses CPython 3.14.10, PyInstaller and Inno Setup 6.7.4, and the installer ships each third-party part with its license. Each dependency installs from a cp314, abi3 or py3 wheel. The Windows version is a changed version of upstream Variety `07dab4c`, and the changes started on 2 December 2026.

PyInstaller 6.22.3 makes a one-folder build, in which 2 programs and the `_internal` folder that they use are in 1 folder. The program `Variety.exe` has no console, and `variety-cli.exe` has a console.

The builtin plugins ship as `.py` source files in the installed build.

A console instance shows its log lines through the stream handler of the `variety` logger. The engine also writes a warning through the root logger with `logging.warning` when internet access is off. The `logging.warning` call also gives the root logger a handler that writes to stderr, the same as upstream.

The installed build selects its translation catalog from the Windows UI language when no language variable is set. The language variables are `LANGUAGE`, `LC_ALL`, `LC_MESSAGES` and `LANG`. A source run reads only these variables.

An Inno Setup installer installs version 0.9.2 for 1 user, with no administrator. The installer script sets `PrivilegesRequired=lowest`.

The release installer `VarietySetup-0.9.2.exe` has 111,314,562 bytes. Its SHA-256 is `C08557537918AAECC3C62D29187F3D39D14855393378DCE02241AB65731CC74F`, and the build used commit `6537498`.

Microsoft Defender found 0 detections before and after a start-and-stop test and an end-to-end test of the release build.

PySide6, shiboken6 and Qt 6.12.1 have the license expression `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`, and Variety uses them under LGPL-3.0-only.

The Qt DLLs and plugins ship unmodified in the one-folder build, and a user can replace them. A replacement must be a compatible Qt version, and the GNU Lesser General Public License version 3 applies to it.

ImageMagick 7.1.2-36 portable ships with its `LICENSE.txt` and `NOTICE.txt` under the ImageMagick License and the licenses of the parts that it contains. The licenses of these parts include LGPL-2.0, LGPL-2.1, LGPL-3.0 and MPL-1.1.

exiv2 0.28.9 in `exiv2.dll` is GPL-2.0-or-later. The file `exiv2.dll` links expat 2.6.3, brotli 1.1.0, zlib 1.3.1 and inih r58. It also links the Adobe XMP Toolkit SDK 4.4.0.

pyexiv2 2.16.1 is under GPLv3.

lxml 6.2.1 links libiconv 1.19, libxml2, libxslt and zlib. The license of libiconv is LGPL-2.1.

The uninstaller is under the Inno Setup License, and its text is in the notices.

`THIRD_PARTY_NOTICES.txt` is the license page of the installer and a file of the installation. The source archives of the third-party GPL and LGPL parts are on the release of the tag `phase4-gate`, at https://github.com/Shootquinn/variety/releases/tag/phase4-gate. The notices file gives the location of these archives, and it gives no written offer to send the source code at a subsequent time.

## Dependency table

Each Linux dependency of upstream Variety has a Windows replacement or a recorded cause that it has none. The tools `variety-slideshow` and `fortune` are not available on Windows, and each function stops the same as upstream when its tool is missing.

| Linux dependency | Used for | Windows replacement | Where in code | Notes |
|---|---|---|---|---|
| bash hook scripts | `set_wallpaper`, `get_wallpaper`, `set_lock_screen` hooks | hook file with extension `.bat`, `.cmd`, `.ps1` or `.py` | `variety/platform/windows/hooks.py` | [Hook scripts](#hook-scripts) |
| DBus (`dbus-python`) | single instance and command passing | named mutex `Local\Variety-<sid>-<pid>` and named pipe | `variety/platform/windows/instance.py`, `ipc.py` | [IPC](#ipc) |
| libnotify | notifications | `QSystemTrayIcon.showMessage` | `variety/qt/shell.py` | [Notifications](#notifications) |
| Gio.Settings background | set the wallpaper through `org.gnome.desktop.background` | `SystemParametersInfoW` and the HKCU desktop style values | `variety/platform/windows/wallpaper.py` | [Display modes](#display-modes) |
| AppIndicator | tray icon and menu | `QSystemTrayIcon` with the upstream menu | `variety/qt/tray.py` | upstream used `Gtk.StatusIcon` when AppIndicator was missing |
| xdg-open | open files and folders | `os.startfile` through `open_path` | `variety/platform/windows/shell.py` | [Autostart and shell actions](#autostart-and-shell-actions) |
| `.desktop` autostart | start at sign-in from `~/.config/autostart` | HKCU `Run` value | `variety/platform/windows/autostart.py` | [Autostart and shell actions](#autostart-and-shell-actions) |
| PangoCairo and cairo (`pycairo`) | quote rendering | Pillow renderer | `variety/QuoteWriter.py` | [Quote rendering](#quote-rendering) |
| GdkPixbuf | image reads | Pillow | `variety/Util.py` | same package as `pillow` below |
| GLib main loop | timers and subsequent calls through `GObject.idle_add`, `timeout_add`, `add_mainloop_task` | the injected `Scheduler` | `variety/core/scheduler.py` | [Architecture](#architecture) |
| XDG base directories | configuration and cache folders such as `~/.config/variety` | `%APPDATA%` and `%LOCALAPPDATA%` known folders | `variety/platform/windows/folders.py` | [Paths](#paths) |
| ecryptfs home check | encrypted-home note | none | `variety/Util.py` | the `/home/.ecryptfs/` test gives `False` on Windows, and thus the note does not show |
| `GLib.get_user_special_dir` | Pictures folder | `FOLDERID_Pictures` | `variety/platform/windows/folders.py` | [Paths](#paths) |
| `Gio.File.query_info` | folder icon name | fixed name `folder` | `variety/Util.py` | no lookup |
| `/usr/share/backgrounds` | default wallpaper source | `%WINDIR%\Web\Wallpaper` | `variety/platform/windows/folders.py` | [Paths](#paths) |
| GExiv2 | image metadata | pyexiv2 | `variety/core/metadata.py` | a tag that is not UTF-8 removes all data of its Exif, IPTC or XMP section, and GExiv2 removed only that tag |
| `fc-match` | font files through fontconfig | HKCU and HKLM `Fonts` registry lists | `variety/platform/windows/fonts.py` | [Imaging](#imaging) |
| `Gio.File.trash` | move to trash | `SHFileOperationW` to the Recycle Bin | `variety/platform/windows/shell.py` | [Autostart and shell actions](#autostart-and-shell-actions) |
| `Gtk.Clipboard` | copy to the clipboard | `QClipboard` | `variety/qt/clipboard.py` | [Architecture](#architecture) |
| `pkexec` | repair of folder permissions | none | `variety/Util.py` | the call raises `PlatformUnsupported`, and the user gets a notification |
| `gedit` | Edit config | `notepad.exe`, and Variety waits until it closes | `variety/platform/windows/shell.py` | [Autostart and shell actions](#autostart-and-shell-actions) |
| `variety-slideshow` | slideshow | none | `variety/core/commands.py` | the slideshow starts when Variety finds the tool. When the tool is missing, the slideshow does not start, the same as upstream |
| `killall` | stop the slideshow | none | there is no call in `variety/` | 0 lines of code call `killall` |
| `fortune` | Fortune quote source | none | `variety/plugins/builtin/quotes/FortuneSource.py` | the source gives no quote when the tool is not found |
| user quote command | quotes from a command, `CustomUnixCommand` with POSIX `shlex.split` | the same split, with no console window | `variety/plugins/builtin/quotes/CustomUnixCommand.py` | [Imaging](#imaging) |
| `Gdk.Display`/`Gdk.Screen` | monitor queries | `EnumDisplayMonitors`, in physical pixels | `variety/platform/windows/display.py` | [Imaging](#imaging) |
| GTK 3 (`pygobject`) | user interface, with Gdk | `PySide6_Essentials` 6.12.1 with `shiboken6` | `variety/qt/` | [Architecture](#architecture) |
| `Gtk.show_uri` | help through a `ghelp` URI | removed with the GTK files | no caller | [Architecture](#architecture) |
| `webbrowser.open_new_tab` | open web links | `os.startfile` through `open_url` | `variety/platform/windows/shell.py` | `http` and `https` only |
| ImageMagick `convert`/`magick` | image filters | `magick.exe` on the `PATH` if it is not in `System32`, or the bundled ImageMagick | `variety/platform/windows/tools.py` | `convert` is not used |
| SVG and JXL readers | SVG and JXL wallpapers through GdkPixbuf loaders | none | `variety/Util.py` | Pillow has no reader, and `is_image` accepts the file-name suffix but refuses the file when it reads the contents. The download code removes data that is not an image, does not use it and writes 1 line to the log |
| `setuptools-gettext` | translation catalogs through msgfmt | `packaging/windows/msgfmt.py`, standard library only | `packaging/windows/build.py` | build only |
| `setuptools` | build backend | the same, `>= 62.3.0` | `pyproject.toml` | build only |
| `pylint` | lint test | pinned 4.1.5 | `requirements-dev-windows.txt` | development only |
| `beautifulsoup4` | HTML parse | the same, pinned 4.15.0 | `requirements-windows.txt` | same on Linux |
| `lxml` | HTML and XML parse | the same, pinned 6.2.1 | `requirements-windows.txt` | [Build and freeze](#build-and-freeze) |
| `configobj` | configuration file | the same, pinned 5.0.9 | `requirements-windows.txt` | same on Linux |
| `requests` | downloads | the same, pinned 2.34.2 | `requirements-windows.txt` | same on Linux |
| `pillow` | images | the same, pinned 13.0.0 | `requirements-windows.txt` | also replaces GdkPixbuf |
| `httplib2` | downloads | the same, pinned 0.32.1 | `requirements-windows.txt` | same on Linux |
| `packaging` | version compare | the same, pinned 26.4 | `requirements-windows.txt` | same on Linux |

The pin table gives the version of each distribution in `requirements-windows.txt`, `requirements-core.txt` and `requirements-dev-windows.txt`. The column "Requirement files" names these 3 files as windows, core and development.

| Distribution | Version | Requirement files |
|---|---|---|
| beautifulsoup4 | 4.15.0 | windows, core |
| lxml | 6.2.1 | windows, core |
| configobj | 5.0.9 | windows, core |
| requests | 2.34.2 | windows, core |
| pillow | 13.0.0 | windows, core |
| httplib2 | 0.32.1 | windows, core |
| packaging | 26.4 | windows, core |
| PySide6_Essentials | 6.12.1 | windows |
| pyexiv2 | 2.16.1 | windows, core |
| soupsieve | 4.1.4 | windows, core |
| typing_extensions | 4.16.0 | windows, core |
| certifi | 2026.11.20 | windows, core |
| charset_normalizer | 3.5.3 | windows, core |
| idna | 3.20 | windows, core |
| urllib3 | 2.8.0 | windows, core |
| pyparsing | 3.3.3 | windows, core |
| shiboken6 | 6.12.1 | windows |
| pytest | 9.2.0 | development |
| pytest-timeout | 2.4.0 | development |
| pylint | 4.1.5 | development |
| pyinstaller | 6.22.3 | development |
| pyinstaller-hooks-contrib | 2026.10 | development |
| winrt-runtime | 4.2.1 | development |
| winrt-Windows.System.UserProfile | 4!10.0.28000.2957 | development |
| winrt-Windows.Storage | 4!10.0.28000.2957 | development |

## Upstream adoption

Upstream can use the core split when it has a Linux `Platform` backend and a branch for that backend in `get_platform()`. The Linux backend can be the `LegacyScriptsPlatform` of the Architecture section.

The first core split is on branch `win/phase1-core` at commit `a31608b`, with the GTK shell, `FakePlatform` and a `WindowsPlatform` skeleton. Each member of that skeleton raises `NotImplementedError`. On that branch, `Platform` has 20 members and `EngineFacade` has 50 members. The Windows version has the Qt shell, 21 `Platform` members and 51 `EngineFacade` members.

The 5 repairs that also apply on Linux are in different commits, and thus upstream can apply 1 repair without the other 4. Commit `d718101` repairs `collapseuser`, `87eddcb` repairs profile paths, and `13d238f` splits `favorites_operations` at the last `:`. Commit `a627fa7` makes `file_in` compare paths after `os.path.normcase`, and `f902fab` makes the start code ignore SIGQUIT when the `signal` module does not have it. Commit `87eddcb` also changes `variety/core/headless.py`, which is a file of the Windows version only.

Variety has 2 more repairs that also apply on Linux, and commit `a21ccc2` holds the first. In this commit, `Util.copy_with_replace` uses `os.replace`, because the upstream `os.rename` failed at each start of a profile after the first start.

The second repair is in commit `48a47dd`, together with the changes to the file-name sanitizer in `Util.py` and `Downloader.py`. Before this repair, `ImageFetcher.fetch` held the image file open while it renamed `<path>.partial`, and thus each fetched image failed with `WinError 32`. Commit `48a47dd` adds a `with` block that closes the file before `ImageFetcher.fetch` renames it.

The tests and the packaging files have 3 conditions that apply when upstream uses these changes.

The upstream test `test_download_one` of `TestWallhavenDownloader` cannot pass, and the test harness marks it as an expected failure by its node id. The test imports the module `variety.Util` and calls `Util.is_image` on it. `is_image` is a method of the class `Util`, and thus the call raises `AttributeError`.

The upstream packaging files contain 22 lines that name removed modules, and these lines stay as upstream wrote them. The lines are 21 lines of `debian/changelog` and 1 line of `debian/control`.

The characterization tests record how upstream Variety operates, and their adapter patches `variety.Util.subprocess`, not `variety.VarietyWindow.subprocess`. The file `variety/VarietyWindow.py` left the branch with the GTK modules, and thus the adapter cannot patch a name in that module.

No test ran the core or the Qt shell on Linux. Upstream can use them on Linux when it adds a Linux backend and its branch in `get_platform()`.

## User interface reference

The first table gives each difference from upstream in the tray, the dialogs, Preferences and the thumbnails, and each upstream item that stays the same.

| Item | Upstream | Windows | Code path |
|---|---|---|---|
| Trash, Copy and Move after an automatic change | 1 timer for each change | 1 timer, which each change starts again, and then the items get the condition of the last change | `variety/qt/tray.py` |
| Scroll wheel on the tray icon | next or previous wallpaper | no effect, Qt does not send the event on Windows | `variety/qt/tray.py` |
| `slideshow_custom_folder` under the home folder | reads back as the Pictures folder | reads back as the Pictures folder, the same defect as upstream | `variety/Options.py` |
| Clock tooltip with `{PROFILE_PATH}` and folder-permissions message | translated text | English, 0 of 18 catalogs translate them | `tests/checks/test_catalogs.py` |
| `.jxl` and `.avif` thumbnails | shown | no Qt reader, thumbnail row of size 0 with 1 warning | `variety/qt/thumbs/loader.py` |
| Quote, then Preferences, in the tray menu | opens the Wallpaper page | opens the Quotes page | `variety/qt/tray.py` |
| Quit with a native file, folder, color or font dialog open | not applicable | ends through the 15 s forced exit of the engine | `variety/core/engine.py` |
| Text size | no option | `text_size_system` and `text_size_percent` follow or override the Windows "Text size" | `variety/qt/preferences/general.py` |
| Preferences pages | fixed size | each page in a scroll area, Quotes page fits 640 px | `variety/qt/preferences/page.py` |
| Dialogs on a 640 × 312 screen area | not applicable | holds at 100 % text, a dialog scrolls at 225 % text | `variety/qt/preferences/` |
| Layout waivers | Glade layout | `scrolled_window`, `wallhaven_apikey_spacer_label`, `label1`, `box28`, `box32`, `quotes_sources_grid`, `scroll_tip` | `tests/qt/glade_waivers.csv` |
| `error_favorites` text | red | the text color of the palette | `variety/qt/preferences/general.py` |
| Stored font | Pango form | the same Pango form, `Times New Roman, 30`, from the Qt font dialog | `variety/core/fontspec.py` |
| Digits of tray icons 1-4 | upstream images | the same images, with pixels of color at the edges of each digit at 16 to 48 px | `variety/qt/tray.py` |
| About logo | framed | no frame on a dark background | `variety/qt/dialogs/about.py` |
| Welcome picture | Linux top panel | the same picture of a Linux top panel | `variety/qt/dialogs/welcome.py` |
| `slideshow_sources_enabled` | no handler | applies on toggle | `variety/qt/preferences/slideshow.py` |
| `change_lock_screen_box` | no apply | does not show on Windows, and applies on toggle where it shows | `variety/qt/preferences/bindings.py` |
| 2 Downloading labels | launcher drop target | the same text, no drop target | `variety/qt/preferences/downloading.py` |
| Stored `slideshow_monitor` after the end of the screen list | not applicable | shows All | `variety/qt/preferences/bindings.py` |
| 3 text views | scrolled-window widget | each view scrolls with no scrolled-window widget | `tests/qt/glade_waivers.csv` |
| `copyto_read_permissions_warning` | `can_read` always `True` | does not show | `variety/qt/preferences/customize.py` |
| Edit Favorite Operations dialog, Cancel | not applicable | no apply | `variety/qt/preferences/customize.py` |
| `copyto_encrypted_note` | shown on an encrypted home | does not show on Windows | `variety/qt/preferences/bindings.py` |
| Red notes `copyto_encrypted_note` and `copyto_write_permissions_warning` | red | window text color | `variety/qt/preferences/customize.py` |
| Active thumbnail mark | fixed orange | `Highlight` of the palette, thickness `max(2, round(breadth / 24))` | `variety/qt/thumbs/delegate.py` |
| `copyto_fix_permissions` | runs `pkexec chmod` | a notification that names no command | `variety/qt/preferences/customize.py` |
| Quit while a call that reads a thumbnail does not return | not applicable | tray icon removed immediately, 5 s wait, 1 warning, the process ends when the call that reads the thumbnail returns | `variety/qt/shell.py` |
| Strip longer than the screen | not applicable | wider by its scroll bar, thumbnails at full size | `variety/qt/thumbs/window.py` |
| Sources preview when Preferences closes | the timer fired | canceled | `variety/qt/preferences/dialog.py` |
| Tray rating submenu | radio items | check marks | `variety/qt/tray.py` |
| Contrast theme | GTK theme | the Qt `windows11` style draws push buttons, the selected tab and disabled button text in the colors of the style. The contrast against `#202020` is 1.18 for the button face `#2d2d2d` and 1.35 for the button edge `#363636`. The 2 values are below the 3:1 of WCAG 2.2 SC 1.4.11 | none |
| Disabled labels in the light color mode of Windows | not applicable | link label `#787878`, plain label `#9b9b9b`, cause not found | none |
| Disabled `LinkLabel` that has words around its link | not applicable | plain text, no underline | `variety/qt/dialogs/_parts.py` |

The second table gives the conditions in the Qt shell code and its tests that a user does not see.

| Item | Upstream | Windows | Code path |
|---|---|---|---|
| Thumbnail-menu test for a point with no row | not applicable | the test sends its event to a point that is not in the viewport, and the menu handler reads only `indexAt` | `tests/qt/test_thumbs_menu.py` |
| Result of the thumbnail loader, queued after stop | not applicable | race repaired | `variety/qt/thumbs/loader.py` |
| Thumbnail decode | 1 thread | 4 pool threads | `variety/qt/shell.py` |
| `Shell.close` | not applicable | queues `pool.deleteLater()` on the event loop after the loop stopped, no effect in production | `variety/qt/shell.py` |
| 4 tasks that list thumbnail files after 4 `stop()` calls | not applicable | they hold the 4 pool threads, the first task of the next window waits | `variety/qt/thumbs/loader.py` |
| `Loader._deliver` | not applicable | raises `KeyError` on a queued result of the active task set after the removal of its table entry, and no code path causes this condition | `variety/qt/thumbs/loader.py` |
| Test rule that finds thumbnails cut across the strip | not applicable | the test does not apply the rule when the strip is as wide across as the screen | `variety/core/thumbs.py` |
