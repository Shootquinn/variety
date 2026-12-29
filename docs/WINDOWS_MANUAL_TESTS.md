# Manual tests for Variety on Windows

The checklist gives the checks on a physical computer for the functions that a script cannot see.

The tester uses the Variety installer and a Windows 11 x64 computer. The installed build is the PyInstaller program that the installer ships. Checks 7, 9, 10, 21, 34 and 35 also use display scales from 150 % to 300 %. Check 9 uses a 1920 × 1080 display, and checks 32, 33 and 35 use 2 monitors. The tester sets the scale in Settings > System > Display > Scale.

Each check gives 1 step and its expected result, and the tester puts a mark in the box of the check when the result agrees.

The checks follow the sequence in which a user uses Variety, from the installation to the removal.

## Install

1. [ ] Download the installer from the release page, and start it at the scale that is set for the display. Write down the SmartScreen or Smart App Control message, if one shows. All scales are applicable. Write down the scale. The wizard pages and the license page show all text at that scale. The license page scrolls through the third-party notices.

## First run

2. [ ] Download the installer again from the release page, and start this copy. Write down the SmartScreen or Smart App Control message and the alternatives that it gives.
3. [ ] Start Variety from the Start menu entry that Start search finds. Start search shows the Variety entry, and the entry starts Variety.

## Tray, notifications and thumbnail strip

4. [ ] Make Variety show a notification. Give the path of 1 image file to `variety-cli.exe` in a console while Variety runs. Variety shows the notification "Added to queue". The notification and the notification center show the name `Variety.exe` and the Variety icon.
5. [ ] Look at the notification of step 4. The check passes when the notification shows all of its title and its text, and its icon is sharp.
6. [ ] Open the tray menu. The tray icon and each menu item are clear and complete.
7. [ ] Look at the tray icon at a display scale of 150 %, 200 % and 300 %. The icon is sharp at each scale.
8. [ ] Look at the digit of each tray icon with a number at the scale that is set for the display. Select each digit with "Indicator icon" on the Customize tab of Preferences, from "Number 1" to "Number 4". All scales are applicable. Write down the scale and how each digit looks.
9. [ ] Open the tray menu on a 1920 × 1080 display at 250 % and at 300 %. The menu shows a second column, and the Quit item is in the menu on the screen.
10. [ ] Open the tray menu at 300 % while a wallpaper with a 60-character file name shows. The menu shows the file name, and the menu stays on the screen.
11. [ ] Open the tray menu at the taskbar and near an edge of the screen. All edges are applicable. Write down the edge and how the menu opened. The check passes when the menu has its frame, and it opens fully on the screen at each location.
12. [ ] Put the thumbnail strip at Bottom, Top, Left and Right. Open the strip with History, Wallpaper Selector or Recent Downloads in the tray menu. Use Position in the right-click menu of a thumbnail. At each position, the strip touches the edge of the work area. The strip is not in front of the taskbar, also when the Windows setting "Automatically hide the taskbar" is on.
13. [ ] Move the pointer near each end of a thumbnail strip that is longer than the screen. A strip is longer than the screen when its thumbnails together are longer than the edge of the work area. The strip scrolls faster near the end. It stops when the pointer is not near the end, and while the right-click menu of a thumbnail is open.
14. [ ] Right-click a thumbnail. The menu opens at the pointer with its frame on the screen. A click at a different location closes the menu, and the strip scrolls again.
15. [ ] Click a thumbnail while Notepad is the active window. Notepad stays the active window, and the tester writes down if the strip shows on the taskbar.
16. [ ] Left-click the tray icon. The tray menu opens, and a click at a different location closes it.
17. [ ] Set the tray icon option to None. The option is "Indicator icon" on the Customize tab of Preferences. A notification shows, and the icon stays for approximately 6 s and then goes. Set the option back to the value that it had before the check.

## Preferences

18. [ ] Set a contrast theme in Settings > Accessibility > Contrast themes. A selected source row in Preferences > General shows the outline of its empty check box.
19. [ ] With the contrast theme on, select "Contain this color" in Preferences > Filtering. The frame of the color sample turns white.
20. [ ] With the contrast theme on, find the push buttons and the selected tab of Preferences. Each push button and the selected tab show a label that the tester can read. Then turn the contrast theme off.
21. [ ] Open each dialog and each Preferences tab on the display at 100 %, 150 %, 200 % and 300 %. The dialogs are About, Welcome, Privacy Notice, Edit Favorite Operations and each dialog that adds a source. Write down the title of each dialog. The check passes when each dialog and each tab shows all its text and controls at each scale.
22. [ ] While Variety runs, apply a new value with the Windows "Text size" slider. The open windows and the tray menu change to the new text size after a short time.
23. [ ] Look at the title bar and the window frame of Variety in light mode and in dark mode. The title bar and the frame follow each mode.
24. [ ] Use the native folder, file, color and font dialogs of Preferences with the keyboard. Each dialog opens, and the keyboard operates each dialog fully.
25. [ ] While a native dialog is open, select Quit in the tray menu. No Variety process runs after 20 s. Then start Variety again from the Start menu entry.
26. [ ] As an optional check, set a different contrast theme and do the checks 18 to 20 again. Checks 18 to 20 give the same results with this theme. Then turn the contrast theme off.

## Shell and hooks

27. [ ] Open the configuration file with Edit config. Notepad opens the file, and Variety waits until Notepad closes, also with the Store version of Notepad.
28. [ ] Click an http link in Variety. The default browser opens the link.
29. [ ] Install a `get_wallpaper` hook that prints a path with non-ASCII characters. Put the hook file in the `scripts` folder of the profile folder, for example `%APPDATA%\variety\scripts\get_wallpaper.bat`. The file name ends in `.bat`, `.cmd`, `.ps1` or `.py`. The hook writes the path to its standard output and stops with exit code 0. Variety gets the path with no change to its characters. Then remove the hook.
30. [ ] Start Variety in the session of a second user, with fast user switching. A second user on the computer is necessary for this check. The second user gets a different Variety instance.

## Reboot

31. [ ] Set "Start Variety when the computer starts" on the General tab of Preferences, and start the computer again. Variety starts after the sign-in.

## High DPI and two monitors

2 monitors and a display at a scale of 150 % or more are necessary for checks 32 to 35.

32. [ ] Open the thumbnail strip with 2 monitors connected. Open it with History, Wallpaper Selector or Recent Downloads in the tray menu. The strip shows on the primary display.
33. [ ] With 2 monitors, select the Span display mode. The wallpaper fills the 2 monitors as 1 image.
34. [ ] On a display at 150 %, let Variety set a wallpaper. The check passes when the wallpaper fills the display and is sharp.
35. [ ] Move Preferences between 2 monitors at different scales. Preferences shows again at the new scale, and no text or control is cut.

## Sleep and resume

36. [ ] Put the computer to sleep while the change timer runs. After sleep, Variety runs and the timer changes the wallpaper again.

## Uninstall

37. [ ] Uninstall Variety from Settings > Apps. The entry shows the name, the version and the size, and then Variety goes from the list. The folder `%LOCALAPPDATA%\variety` and the profile folders stay on the computer, for example `%APPDATA%\variety` of the default profile.

A mark in each box shows that the installed build passes each check that a script cannot make.
