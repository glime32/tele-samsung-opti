# tele-samsung-opti

Python and Node scripts to trim and speed up `.wgt` packages on a Samsung Tizen 9 TV (tested on a 2024 QLED Q72D with 1,832 MB of RAM): less background memory, faster app launches, less wasted work on the ARMv7 CPU, and 5.1 MB stripped across packages. [Version française](README.md)

`tools/fabriquer.py` reads the upstream `.wgt` archives, patches files directly at the source (no extra CSS override sheet stacked on top), strips JS/CSS comments and dead assets, validates every JS file (`node --check`) and XML manifest, and writes the optimized archives. If a newer upstream release changes an expected anchor, the script stops instead of guessing.

## What each package changes

| Package | `.wgt` size | Changes applied |
| --- | --- | --- |
| **AeroTizen** (`DclHome001.Home`) | `3.50 MB → 269 KB` | Backports upstream fixes `#481` (cached `getAppMetaData`, `1,111 ms → 3 ms`), `#550` (filtered Settings slider subscription, `68 ms → 6 ms`), and `#554` (direct `transform` on `.rows`, `42 ms → 23 ms`); 60 s RAM cache for the Native Home check in `prepareAppLaunch()` (zero flash read before app launches); skips `/home` HTTP call on resume in native mode; strips 11 unused locales (`-204 KB` in `launcher-ui.js`); replaces `launcher-diagnostics.js` with a 350 B stub (zero IndexedDB / XHR / flash writes); strips blurred shadows, transitions, and `will-change` directly in `theme-classic.css` and `launcher-ui.css`; adds `contain: layout style` to tiles; lazy-loads the 7 other themes; drops non-Latin fonts (`606 KB`) and dead weather photos (`2.4 MB`); slows HDMI polling from 5 s to 60 s; strips comments in `service/*.js`. |
| **TizenTube** (`xvvl3S1TT1.TizenTubeStandalone`) | `1.17 MB → 1.01 MB` | Pure-Node 8 KB fast-path proxy (`scripts/tizentube-proxy.js`): once the 2 host certs are cached on disk, skips loading `3.7 MB` of Express, `node-forge`, `adbhost`, `chrome-remote-interface`, and port `8100` (`legacy.js` kept for boot #1, stripped of `1.00 MB` of comments/whitespace); pre-compiled OpenSSL `SecureContext` with one reused `tls.Server`/`http.Server`; `keepAlive` `https.Agent` + `TCP_NODELAY`; 0 ms proxy drop for ad hosts (leaving `s.youtube.com` intact for watch history); drops unused dev files (`package-lock.json`, `service/utils/*`); strips 30 unused locales from `userScript.js` (`662 KB → 408 KB`) and serves it from RAM (`/__tt_userscript.js`); disables list/scroll animations in Cobalt's `window.tectonicConfig`; removes hot `console.log`/`console.info` calls; backports `#808` (TV-only proxy check), `#816` (Volume keys keep screen off), and `#818` (`MediaSource.isTypeSupported` 4K 60fps); extends home promo/masthead filtering (`header`, `tvMastheadRenderer`, `carouselHeaderRenderer`, `bannerPromoRenderer`, scroll continuations); disables hover previews, DeArrow, and update checks by default. |
| **Tizen Homebrew** (`GJBBYNLkgP.TizenHomebrew`) | `1.92 MB → 396 KB` | Strips uncompressed `1.62 MB` background `ui/dist/theme.wav` and disables `AudioContext`; sets `on-boot="false"`, `auto-restart="false"`, and `background-support="disable"`. |
| **StremCompat** (`StrmCompat.App`) | `1.49 MB → 1.35 MB` | `background-support="disable"` (0 MB RAM when closed); idle Node shutdown tightened from 90 s to 30 s; adds `keepAlive` agents and `TCP_NODELAY` to the video/seek proxy (`service/server/proxy.js`); strips 8 unused server locales (`fr.json` kept); strips `-96 KB` of comments in `service/*.js`; defaults `uiLook` to `light` and `discoverMax` to `80`. |
| **Twellie** (`Twellie001.Twellie`) | `147 KB → 106 KB` | Fixes the upstream duplicate `channel-page-scene.js` script tag in `index.html`; removes 10 unused locale scripts and 8 web favicons; strips `-53 KB` of JS comments; defaults to French and `pageSize = 20`; lowers AVPlay start/resume buffers (1 s / 2 s); removes transitions and `box-shadow` directly in `ui/styles.css`. |
| **Moonlight** (`MoonLightS.MoonlightWasm`) | `2.45 MB` | `on-boot="false"`, `auto-restart="false"`, and `background-support="disable"` (0 MB RAM at boot and when closed). |
| **TV Installer** (`TboxInst01.Installer`) | `190 KB` | `on-boot="false"`, `auto-restart="false"`, and `background-support="disable"`. |

TV-side system settings that speed up every menu (disabling **HbbTV** on terrestrial TV, blocking only Samsung's 11 ad/ACR/OTA domains via NextDNS without breaking French replay apps or Netflix, disabling Netflix hover previews) are listed in [docs/reglages-tele.md](docs/reglages-tele.md).

## Build and install

**Download:** [latest release](https://github.com/glime32/tele-samsung-opti/releases/latest), ready to use.

Place the upstream `.wgt` files in `sources/` (or pass `--source`), then run:

```sh
python3 tools/fabriquer.py --source sources --sortie construit --tv-ip 192.168.1.X
python3 tools/essais.py --dossier construit
./scripts/installer.sh --tv 192.168.1.X --dossier construit
```

Requires Python 3, Node.js, OpenSSL (for the local TLS test), and a signing/install tool such as [AeroTizen](https://github.com/helalaou/AeroTizen). After installation, hold Power until the Samsung logo appears so host certs cache on disk and the 8 KB fast-path proxy takes over on the next boot.

## Tests

```sh
python3 tools/essais.py
```

Checks script syntax, runs `scripts/tizentube-proxy.js` locally with a temporary self-signed CA (verifying 0 ms ad-host drops, TLS MITM, and RAM-served `/__tt_userscript.js`), and runs `node --check` on every JS file inside every `.wgt` in `construit/`.

MIT for these scripts. Upstream applications (AeroTizen, TizenTube, Tizen Homebrew, StremCompat, Moonlight, Tizen Toolbox, Twellie) keep their own licenses and are not redistributed in this repository.
