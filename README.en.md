# tele-samsung-opti

Python and Node scripts to trim and speed up `.wgt` packages on a Samsung Tizen 9 TV (tested on a 2024 QLED Q72D with 1,832 MB of RAM): less background memory, faster app launches, and less wasted work on the ARMv7 CPU. [Version française](README.md)

`tools/fabriquer.py` reads the upstream `.wgt` archives, patches the files directly at the source (no extra CSS override sheet stacked on top), checks JS (`node --check`) and XML syntax, and writes the optimized archives. If a newer upstream release changes an expected anchor, the script stops instead of guessing.

## What each package changes

| Package | Changes applied |
| --- | --- |
| **AeroTizen** (`DclHome001.Home`) | 60 s in-memory cache for the Native Home check inside `prepareAppLaunch()` (avoids an async flash read before every app launch); skips the unused `/home` HTTP call on resume in native mode; strips 11 unused locales from `launcher-ui.js` (`-204 KB`); replaces `launcher-diagnostics.js` with a 350 B stub (zero IndexedDB / XHR / flash writes on Home presses); removes blurred shadows, transitions, and `will-change` directly in `theme-classic.css` and `launcher-ui.css`; adds `contain: layout style` to tiles; lazy-loads the 7 other themes; slows native HDMI polling from 5 s to 60 s; removes unused weather wallpapers (`3.5 MB → 862 KB`). |
| **TizenTube** (`xvvl3S1TT1.TizenTubeStandalone`) | Pure-Node 8 KB fast-path proxy (`scripts/tizentube-proxy.js`): once the 2 host certs are cached on disk, skips loading `3.7 MB` of Express, `node-forge`, `adbhost`, `chrome-remote-interface`, and port `8100` (keeping `legacy.js` as first-boot fallback); pre-compiled OpenSSL `SecureContext` with a single reused `tls.Server`/`http.Server`; `keepAlive` `https.Agent` + `TCP_NODELAY`; 0 ms proxy drop for ad hosts (leaving `s.youtube.com` intact for watch history); strips 30 unused locales from `userScript.js` (`662 KB → 408 KB`) and serves it from RAM (`/__tt_userscript.js`); disables list/scroll animations inside Cobalt's `window.tectonicConfig`; removes hot `console.log` inside `JSON.parse`; extends home promo/masthead filtering (`header`, `tvMastheadRenderer`, `carouselHeaderRenderer`, `bannerPromoRenderer`, scroll continuations); turns off hover previews, DeArrow, and update checks by default (still toggleable in settings). |
| **StremCompat** (`StrmCompat.App`) | `background-support="disable"` (0 MB RAM when closed); idle Node shutdown tightened from 90 s to 30 s; adds `keepAlive` HTTP/HTTPS agents and `TCP_NODELAY` to the video/seek proxy (`service/server/proxy.js`); defaults `uiLook` to `light` and `discoverMax` to `80`. |
| **Moonlight** (`MoonLightS.MoonlightWasm`) | `on-boot="false"`, `auto-restart="false"`, and `background-support="disable"` (0 MB RAM at boot and when closed). |
| **TV Installer** (`TboxInst01.Installer`) | `on-boot="false"`, `auto-restart="false"`, and `background-support="disable"`. |
| **Twellie** (`Twellie001.Twellie`) | Fixes the upstream duplicate `channel-page-scene.js` script tag in `index.html`; strips 10 unused locale scripts (keeps `en` + `fr`); defaults to French and `pageSize = 20`; lowers AVPlay start/resume buffers (1 s / 2 s); removes transitions and `box-shadow` directly in `ui/styles.css`. |

TV-side system settings that speed up every menu (disabling **HbbTV** on terrestrial TV, blocking only Samsung's 11 ad/ACR/OTA domains via NextDNS without breaking French replay apps or Netflix, disabling Netflix hover previews) are documented in [docs/reglages-tele.md](docs/reglages-tele.md).

## Build and install

Place the upstream `.wgt` files in `sources/` (or pass `--source`), then run:

```sh
python3 tools/fabriquer.py --source sources --sortie construit --tv-ip 192.168.1.X
python3 tools/essais.py --dossier construit
./scripts/installer.sh --tv 192.168.1.X --dossier construit
```

Requires Python 3, Node.js, OpenSSL (for the local TLS test), and a signing/install tool such as [AeroTizen](https://github.com/helalaou/AeroTizen). After installation, hold the Power button until the Samsung logo appears so the host certs cache on disk and the 8 KB fast-path proxy takes over on the next boot.

## Tests

```sh
python3 tools/essais.py
```

Checks JS/shell syntax, spins up `scripts/tizentube-proxy.js` locally with a temporary self-signed CA (verifying 0 ms ad-host drops, TLS MITM, and RAM-served `/__tt_userscript.js`), and validates any `.wgt` archives in `construit/`.

MIT for these scripts. Upstream applications (AeroTizen, TizenTube, StremCompat, Moonlight, Tizen Toolbox, Twellie) keep their own licenses and are not redistributed in this repository.
