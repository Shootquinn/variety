**Variety is in [maintenance mode](https://github.com/varietywalls/variety/issues/736). While we appreciate your interest, the current maintainers do not have the time to triage all issues and make major changes to the project.**

# Variety

Variety is a wallpaper manager for Linux systems. It supports out-of-the-box most Linux desktop environments, and can be configured to work
on more esoteric ones.

It can use local images or automatically download wallpapers from Wallhaven, Unsplash, Bing, Reddit and other online sources,
allows you to rotate them on a regular interval, and provides easy ways to separate the great images from the junk.
Variety can also display wise and funny quotations or a nice digital clock on the desktop.

Where supported, Variety sits as a tray icon to allow easy pausing and resuming.
Otherwise, its desktop entry menu provides a similar set of options.

## Screenshot

![Screenshot from 2022-07-30 16-36-55](https://user-images.githubusercontent.com/1457048/181916884-8a388e15-67dc-45ff-a8e2-e05aac7fca91.png)


## Windows

Download the installer: [VarietySetup-0.9.2-u1.exe](https://github.com/Shootquinn/variety/releases/download/win-0.9.2-u1/VarietySetup-0.9.2-u1.exe) (Windows 11, 64-bit; [release notes](https://github.com/Shootquinn/variety/releases/tag/win-0.9.2-u1)). It installs over an earlier version and keeps your settings. The installer is per-user and needs no administrator rights. Build notes are in [docs/PORTING_NOTES.md](docs/PORTING_NOTES.md).

## Installation

To run Variety you will need Python 3.9+.

### As a system package

Variety is available in the distro repositories of:

- [Arch Linux](https://archlinux.org/packages/extra/any/variety/)
- [Debian](https://packages.debian.org/search?keywords=variety)
- [Fedora](https://www.rpmfind.net/linux/rpm2html/search.php?query=variety)
- [OpenSUSE](https://software.opensuse.org/package/variety?search_term=variety)
- [Ubuntu](https://packages.ubuntu.com/search?keywords=variety)
- [NixOS](https://search.nixos.org/packages?show=variety&type=packages&query=variety)

On a recent Ubuntu or Debian-based system (Universe repository has to be enabled on Ubuntu):
```
sudo apt update && sudo apt install variety
```

### Ubuntu PPA
Variety backports to older Ubuntu releases are available at this PPA: https://launchpad.net/~variety/+archive/ubuntu/stable.
The PPA usually provides newer releases than the ones available in the Universe repository:

```
sudo add-apt-repository ppa:variety/stable
sudo apt update
sudo apt install variety
```

If you have added the PPA, you may also install [Variety Slideshow](https://github.com/peterlevi/variety-slideshow) – a pan and zoom image slideshow/screensaver, which is an nice optional addition and integrates well into Variety. It is not available in the standard Ubuntu Universe repository.

```
sudo apt install variety-slideshow
```

### Install from source

#### Build Requirements

To build Variety from source, you will need the following:

- setuptools
- setuptools-gettext

#### Runtime Requirements

To actually run Variety, you will also need the following:

- GTK+ 3
- gexiv2
- libnotify
- Python libraries: see `pyproject.toml`
- *Optional*: imagemagick (for wallpaper filters)
- *Optional*: feh or nitrogen: used by default to set wallpapers on i3, openbox, and other WMs
- *Optional*: libayatana-appindicator (for AppIndicator support)
- *Optional*: for tray icon support on GNOME, the [GNOME AppIndicator extension](https://github.com/ubuntu/gnome-shell-extension-appindicator)
- *Optional*: libavif-gdk-pixbuf (for avif format support)
- *Optional*: webp-pixbuf-loader (for webp format support)

See `debian/control` for an equivalent list of runtime dependencies on Debian/Ubuntu.

#### Install steps

1. Clone the git repository: `git clone https://github.com/varietywalls/variety.git && cd variety`

2. Create a virtualenv: e.g. `python3 -m venv --system-site-packages ~/variety-venv`.

3. Enable the virtualenv: `source ~/variety-venv/bin/activate`

4. Install variety inside the virtualenv: `pip install -e .`

5. Run `variety` from the command line or its desktop menu entry.

## Launching

Regardless of how you install, you can launch Variety from the dash or applications menu, or by running `variety` in a terminal.

Run `variety --help` to see the command-line options. They allow you to control Variety from the terminal.

## Windows

A user installs Variety on Windows 11 x64 from 1 installer, and a developer runs it from source or builds the installer with 1 command. The installer starts on Windows 10 or a subsequent version, but Windows 10 is not tested and not supported. Arm64 is not tested and not supported. The installer does not ship the Universal C Runtime, which Windows 10 and Windows 11 include.

### Install

The Variety installer installs Variety for 1 user, and an administrator is not necessary. The installation folder is `%LOCALAPPDATA%\Programs\Variety`. The installed build is the PyInstaller program that the installer ships.

1. Download `VarietySetup-<version>.exe` from https://github.com/Shootquinn/variety/releases, the release page of the Windows version of Variety.
2. Start the installer, which has no digital signature. Smart App Control can stop a program with no signature, and it stopped the Variety program `variety-cli.exe` on a test computer.
3. Start Variety from its Start menu entry.

The source code is the repository `Shootquinn/variety` at the `phase4-gate` tag, and the third-party GPL and LGPL source archives are on the same GitHub release. The release is at https://github.com/Shootquinn/variety/releases/tag/phase4-gate.

The installation folder contains `Variety.exe`, which has no console, and `variety-cli.exe`, which has a console. The options `--get` and `--meta` show their output only from `variety-cli.exe`. The Start menu entry and the `Run` registry value start `Variety.exe`. The `Run` value starts Variety at sign-in.

`variety-cli.exe` starts as the primary instance in its console if no Variety instance runs, and Variety stops when that console closes. Each subsequent start of Variety sends its command-line options to the primary instance. Use the Start menu entry to start Variety with no console.

`Variety.exe` does not show Qt warning text, but `variety-cli.exe` shows it in its console.

Notifications show the program name `Variety.exe`, because `Variety.exe` has no version resource and no AppUserModelID.

Variety finds the first `magick.exe` on the `PATH` and uses it when it is not in `System32`. In other conditions, Variety uses the bundled ImageMagick.

A user `.py` hook runs with the installed build when `py.exe` or `python.exe` is on the `PATH`. Without them, Variety does not run the hook and writes a warning to the log.

The uninstaller removes the installation folder, the Start menu entry and the `Run` value. The folder `%LOCALAPPDATA%\variety` and the profile folders stay on the computer, for example `%APPDATA%\variety` of the default profile.

### Run from source

A developer runs Variety from a clone of the repository `Shootquinn/variety` in a Python 3.14 virtual environment.

1. Make the virtual environment with `py -3.14 -m venv .venv` in the clone folder.
2. Install the pinned packages with `.venv\Scripts\python.exe -m pip install -r requirements-windows.txt`.
3. Put `magick.exe` on the `PATH` or in `vendor\imagemagick\`.
4. Start Variety with `.venv\Scripts\python.exe -m variety`.

### Build the installer

One command builds the installer from the clone. The command is `py packaging\windows\build.py --stage all --work <dir>`, and `<dir>` is a work folder that is not in the clone.

The build writes `VarietySetup-<version>.exe` to `dist\installer\`.

### Developer prerequisites

- Python 3.14 with the `py` launcher, 3.14.10 for the release build
- ImageMagick 7.1.2-36 portable Q16 x64, extracted into `vendor\imagemagick\`. Q16 is the ImageMagick build that has a depth of 16 for each color component of a pixel.
- PyInstaller and its hooks, from `requirements-dev-windows.txt`
- Inno Setup 6, 6.7.4 for the release build, installed for 1 user. The compiler shows "Non-commercial use only", but the Inno Setup license lets a person use it "for any purpose, including commercial applications".

A developer finds the Windows replacement for each Linux dependency in [the porting notes](docs/PORTING_NOTES.md#dependency-table), and finds the physical-computer checks in [the manual test checklist](docs/WINDOWS_MANUAL_TESTS.md). [The architecture section of the porting notes](docs/PORTING_NOTES.md#architecture) gives the layers of the Windows version.
