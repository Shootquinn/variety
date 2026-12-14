# Quote fixtures: provenance (TP-6.2)

## Fixtures

`short.json`, `long_wrap.json`, `author_shadow.json`: quote text, author, solid background RGB and option overrides, written for TP-6.2 at S7 (2026-12-14). Each renders on a 1920x1080 solid image with FakePlatform geometry (1920, 1080), scale 1.0.

## Font

The references depend on this host's Times New Roman file, reached as `Serif` normal normal through `WindowsPlatform().find_font_file` (FF-03, CF-02).

| Role | Path | SHA-256 | Size (bytes) |
|---|---|---|---|
| `Serif` (Times New Roman) | `C:\WINDOWS\Fonts\times.ttf` | `0bf1b21b27b370039b60eca23d532c3fe3fb308750d8f13816db70a6cb666804` | 1,190,952 |
| QW-04 [font] control (Consolas) | `C:\WINDOWS\Fonts\consola.ttf` | `cf00b507b3286870cc5064ebd0633c303f70b491a4af25eec2d32df413db0179` | 453,088 |

## References

`ref_short.png`, `ref_long_wrap.png`, `ref_author_shadow.png`: byte copies of the S9 renders `cr_scratch/step6_renders/render_<name>.png`, frozen at S9b after D1 returned 25 PASS, 0 FIX, 0 BLOCK (`cr_scratch/step6_designer_review.md` 6.2). Tolerance 0.002103 (`tests/core/_quote_compare.py`).

| File | SHA-256 |
|---|---|
| `ref_short.png` | `f8c65057e86b332ecb34784d84d3e7e50e765527be45113d4bc4da220f40236a` |
| `ref_long_wrap.png` | `b8f734ec108d126aa7ada3a4adcc6c42b4fa50e016cddc6fb3aeaf9fc25f125d` |
| `ref_author_shadow.png` | `05a9a7f78049ce4c518a8edce9c89dfb66ab457729b3c76e6e3b873b27e1957e` |

## Comparison source (Open Question (f) substitute clause; P-3)

Comparison images are stored outside the clone in `cr_scratch/step6_upstream_look/` (third-party images; none enters the GPL fork). Retrieved 2026-12-14 with `curl` outside pytest.

| File | URL | Retrieved | Shows a quote on a wallpaper | Use |
|---|---|---|---|---|
| `liberiangeek_variety_wallpaper_changer_ubuntu_2.png` (590x361, SHA-256 `79a6aaa1ef477caad886080cdb72cef10425d936bf4bb8907f31915096eb7853`) | https://liberiangeek.net/wp-content/uploads/2012/11/variety_wallpaper_changer_ubuntu_2.png, from the release article "Variety Wallpaper Changer Updated to Version 0.4.12", https://liberiangeek.net/?p=27524 (published 2012-11-27) | 2026-12-14 | yes: a two-line serif quote with a right-aligned author line in a translucent gray rectangle at the right of the screen, the clock below it (Ubuntu desktop, Variety 0.4.12) | **usable** for the D1 look comparison (layout, box, author alignment). Downscaled from the desktop size, so no pixel comparison |
| `gh_readme_181916884.png` (1920x1080, SHA-256 `6129961ed6ecae4dbb2d30d5c0b147c13f38a5b0f0a9bfc462cfca5b35f7964d`) | https://user-images.githubusercontent.com/1457048/181916884-8a388e15-67dc-45ff-a8e2-e05aac7fca91.png, the screenshot in https://github.com/varietywalls/variety README (project site https://peterlevi.com/variety/ redirects there) | 2026-12-14 | no (preferences dialog and tray menu; no quote) | not usable |
| `wb_imgur_KRchc.jpg` (1600x900, SHA-256 `eef08dde0e77cc8f822b94b6db63d67692f6072d32004d31005809681c988f51`) | http://web.archive.org/web/20141229111342im_/http://i.imgur.com/KRchc.jpg, the screenshot on the archived project page http://web.archive.org/web/20141229111342/http://peterlevi.com/variety/ | 2026-12-14 | no (Variety 0.4.10, before quotes) | not usable |

Searched with no usable image: the GitHub wiki (https://github.com/varietywalls/variety/wiki: Home, Plugins, Configuring-the-clock, Writing-plugins hold no image), Launchpad (https://launchpad.net/variety, announcements page), the attachment of https://bugs.launchpad.net/variety/+bug/1541711 ("Add beautiful background for quotes"; the file URL returns 404).
