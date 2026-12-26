#!/usr/bin/env python3
"""Vérifie les scripts locaux, le proxy TizenTube en TLS/MITM réel et les 7 .wgt produits."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_scripts_syntax() -> None:
    for rel in ("scripts/tizentube-proxy.js", "scripts/aerotizen-diag-stub.js"):
        subprocess.run(["node", "--check", str(ROOT / rel)], check=True)
    # Vérifie que le stub AeroStartup déclenche bien afterLoad() (requis pour démarrer inputs/TNT et homewatch)
    stub_test = (
        f"const fs = require('fs'), vm = require('vm');"
        f"let onLoad = null, called = 0;"
        f"const ctx = {{ document: {{ readyState: 'loading' }}, window: null, setTimeout }};"
        f"ctx.window = {{ addEventListener: (ev, fn) => {{ if (ev === 'load') onLoad = fn; }}, setTimeout }};"
        f"vm.runInNewContext(fs.readFileSync({json.dumps(str(ROOT / 'scripts/aerotizen-diag-stub.js'))}, 'utf8'), ctx);"
        f"if (typeof ctx.window.AeroStartup.afterLoad !== 'function' || typeof ctx.window.AeroStartup.captureLaunch !== 'function') process.exit(2);"
        f"ctx.window.AeroStartup.afterLoad(() => {{ called++; }});"
        f"onLoad();"
        f"setTimeout(() => {{ process.exit(called === 1 ? 0 : 3); }}, 50);"
    )
    subprocess.run(["node", "-e", stub_test], check=True)
    subprocess.run(["bash", "-n", str(ROOT / "scripts/installer.sh")], check=True)
    print("OK syntaxe scripts JS, stub AeroStartup.afterLoad et shell")


def test_tizentube_proxy_live(userscript_buf: bytes | None = None) -> None:
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        share = td_path / "share"
        (share / "tizentube-content").mkdir(parents=True)

        proxy_dst = td_path / "index.js"
        proxy_dst.write_text((ROOT / "scripts/tizentube-proxy.js").read_text(encoding="utf-8"), encoding="utf-8")
        sample_us = userscript_buf or b"/* test userscript */ window.__ttTest = true;"
        (td_path / "userScript.js").write_bytes(sample_us)

        ca_key = share / "tizentube-ca.key"
        ca_crt = share / "tizentube-ca.crt"
        subprocess.run(
            [
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                "-keyout", str(ca_key), "-out", str(ca_crt),
                "-days", "30", "-subj", "/CN=TestTizenTubeCA",
            ],
            check=True,
            capture_output=True,
        )
        key_pem = ca_key.read_text(encoding="utf-8")
        crt_pem = ca_crt.read_text(encoding="utf-8")
        for host in ("www.youtube.com", "youtube.com"):
            (share / f"tizentube-host-{host}.json").write_text(
                json.dumps({
                    "caSerial": "01",
                    "expiresAt": int((time.time() + 86400 * 100) * 1000),
                    "key": key_pem,
                    "cert": crt_pem,
                }),
                encoding="utf-8",
            )

        runner = td_path / "runner.js"
        runner.write_text(
            f"""
process.env.TT_TEST_MODE = '1';
process.env.TT_SHARE_DIR = {json.dumps(str(share))};
process.env.TT_PROXY_PORT = '18109';
process.env.TT_PROXY_HOST = '127.0.0.1';
const assert = require('assert');
const net = require('net');
const tls = require('tls');
const mod = require({json.dumps(str(proxy_dst))});

assert.strictEqual(typeof mod.onStart, 'function');
assert.strictEqual(typeof mod.onRequest, 'function');
assert.strictEqual(typeof mod.onStop, 'function');
assert.strictEqual(mod.canUseFastPath(), true);
assert.strictEqual(mod.isBlockedAdHost('googleads.g.doubleclick.net'), true);
assert.strictEqual(mod.isBlockedAdHost('adservice.google.fr'), true);
assert.strictEqual(mod.isBlockedAdHost('s.youtube.com'), false);
assert.strictEqual(mod.isBlockedAdHost('www.youtube.com'), false);

const srv = mod.startFastProxy();
srv.on('listening', () => {{
  const s1 = net.connect(18109, '127.0.0.1', () => {{
    s1.write('CONNECT googleads.g.doubleclick.net:443 HTTP/1.1\\r\\nHost: googleads.g.doubleclick.net:443\\r\\n\\r\\n');
  }});
  let d1 = '';
  s1.on('data', c => d1 += c.toString());
  s1.on('close', () => {{
    assert.strictEqual(d1, '', 'ad host must be dropped without 200');
    const s2 = net.connect(18109, '127.0.0.1', () => {{
      s2.write('CONNECT www.youtube.com:443 HTTP/1.1\\r\\nHost: www.youtube.com:443\\r\\n\\r\\n');
    }});
    s2.once('data', chunk => {{
      assert(chunk.toString().includes('200 Connection Established'));
      const sock = tls.connect({{ socket: s2, servername: 'www.youtube.com', rejectUnauthorized: false }}, () => {{
        sock.write('GET /__tt_userscript.js HTTP/1.1\\r\\nHost: www.youtube.com\\r\\nConnection: close\\r\\n\\r\\n');
      }});
      const bufs = [];
      sock.on('data', c => bufs.push(c));
      sock.on('end', () => {{
        const body = Buffer.concat(bufs).toString('utf8');
        assert(body.startsWith('HTTP/1.1 200 OK'));
        assert(body.includes('application/javascript'));
        srv.close();
        process.exit(0);
      }});
    }});
  }});
}});
setTimeout(() => process.exit(1), 5000);
""",
            encoding="utf-8",
        )
        res = subprocess.run(["node", str(runner)], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Échec test proxy : {res.stderr or res.stdout}")
        # Vérifie aussi le démarrage automatique via require() sans TT_TEST_MODE (comportement Tizen 9)
        tizen_boot = td_path / "tizen_boot.js"
        tizen_boot.write_text(
            f"""
delete process.env.TT_TEST_MODE;
process.env.TT_SHARE_DIR = {json.dumps(str(share))};
process.env.TT_PROXY_PORT = '18113';
process.env.TT_PROXY_HOST = '127.0.0.1';
const net = require('net');
const mod = require({json.dumps(str(proxy_dst))});
if (typeof mod.onStart !== 'function') process.exit(2);
setTimeout(() => {{
  const s = net.connect(18113, '127.0.0.1', () => {{
    s.write('CONNECT doubleclick.net:443 HTTP/1.1\\r\\nHost: doubleclick.net:443\\r\\n\\r\\n');
  }});
  s.on('close', () => process.exit(0));
  s.on('error', () => process.exit(3));
}}, 150);
setTimeout(() => process.exit(1), 4000);
""",
            encoding="utf-8",
        )
        res2 = subprocess.run(["node", str(tizen_boot)], capture_output=True, text=True)
        if res2.returncode != 0:
            raise RuntimeError(f"Échec démarrage auto require() Tizen : {res2.stderr or res2.stdout}")
    print("OK test proxy TizenTube (TLS/MITM + /__tt_userscript.js RAM + coupure pub 0 ms + boot Tizen require)")


def test_abandons(app: str, fichier: Path) -> None:
    """Une réponse abandonnée par la télé doit rendre sa connexion."""
    subprocess.run(["node", str(ROOT / f"tools/essai-abandons-{app}.js"), str(fichier)], check=True)


def test_all_js_in_zip(z: zipfile.ZipFile, fname: str) -> None:
    """Vérifie la syntaxe de chaque fichier .js dans les paquets modifiés."""
    with tempfile.TemporaryDirectory() as td:
        for name in z.namelist():
            if not name.endswith(".js"):
                continue
            p = Path(td) / Path(name).name
            p.write_bytes(z.read(name))
            subprocess.run(["node", "--check", str(p)], check=True)


def test_built_wgts(dossier: Path) -> None:
    expected = [
        ("aerotizen-launcher-3.9.0-tnt4-opti.wgt", "DclHome001.Home"),
        ("TizenTubeCobalt-black-lan-opti.wgt", "xvvl3S1TT1.TizenTubeStandalone"),
        ("StremCompat-v4.9.3-Samsung-opti.wgt", "StrmCompat.App"),
        ("Moonlight-v2.0.0-anime-remote-opti.wgt", "MoonLightS.MoonlightWasm"),
        ("tizen-toolbox-0ram-opti.wgt", "TboxInst01.Installer"),
        ("tizen-homebrew-0ram-opti.wgt", "GJBBYNLkgP.TizenHomebrew"),
        ("Twellie-twitch-opti.wgt", "Twellie001.Twellie"),
    ]
    checked = 0
    for fname, app_id in expected:
        p = dossier / fname
        if not p.is_file():
            continue
        with zipfile.ZipFile(p, "r") as z:
            assert z.testzip() is None, f"Archive corrompue : {fname}"
            names = set(z.namelist())
            assert "signature1.xml" not in names and "author-signature.xml" not in names
            cfg = z.read("config.xml").decode("utf-8")
            ET.fromstring(cfg)
            assert app_id in cfg
            if fname.startswith("aerotizen"):
                js = z.read("js/launcher-ui.js").decode("utf-8")
                assert "__atNC" in js and "Mm=6e4" in js and "translate3d(0,`+-c+`px,0)" in js
                assert "__cwC" in js and "c!==w&&(w=c,l())" in js
                assert "css/perf-boost.css" not in names
                assert "fonts/googlesans/googlesans-arabic-1.woff2" not in names
                test_all_js_in_zip(z, fname)
            elif fname.startswith("TizenTube"):
                us = z.read("service/dist/userScript.js").decode("utf-8")
                assert "enableAnimations=!1" in us and "__ttIsPromo" in us
                assert "__ttMsePatched" in us and "447,448,449" in us
                assert "tlh:{translation:" not in us
                assert "service/package-lock.json" not in names
                test_all_js_in_zip(z, fname)
                with tempfile.TemporaryDirectory() as td:
                    for f in ("index.js", "legacy.js"):
                        test_abandons("youtube", Path(z.extract(f"service/dist/{f}", td)))
            elif fname.startswith("StremCompat"):
                assert 'background-support="disable"' in cfg
                assert "service/lang/ru.json" not in names
                px = z.read("service/server/proxy.js").decode("utf-8")
                assert "PROXY_AGENTS" in px and "setNoDelay" in px
                test_all_js_in_zip(z, fname)
                with tempfile.TemporaryDirectory() as td:
                    z.extractall(td, [n for n in names if n.startswith("service/")])
                    test_abandons("films", Path(td) / "service/server/proxy.js")
            elif fname.startswith("Moonlight"):
                assert 'on-boot="false" auto-restart="false"' in cfg
                assert 'background-support="disable"' in cfg
            elif fname.startswith("tizen-toolbox"):
                assert 'background-support="disable"' in cfg
            elif fname.startswith("tizen-homebrew"):
                assert "ui/dist/theme.wav" not in names
                assert 'background-support="disable"' in cfg
            elif fname.startswith("Twellie"):
                h = z.read("index.html").decode("utf-8")
                assert h.count("channel-page-scene.js") == 1
                assert "lang/de.js" not in names
                assert "assets/icon/favicon.ico" not in names
                pl = z.read("platform/player.js").decode("utf-8")
                assert "PLAYER_BUFFER_FOR_PLAY" in pl
                test_all_js_in_zip(z, fname)
        print(f"OK .wgt : {fname} ({p.stat().st_size:,} o)")
        checked += 1
    if checked == 0:
        print(f"(Aucun .wgt présent dans {dossier}, vérifications d'archives ignorées)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dossier", type=Path, default=ROOT / "construit")
    args = ap.parse_args()
    test_scripts_syntax()
    tt_wgt = args.dossier / "TizenTubeCobalt-black-lan-opti.wgt"
    us_buf = None
    if tt_wgt.is_file():
        with zipfile.ZipFile(tt_wgt, "r") as z:
            us_buf = z.read("service/dist/userScript.js")
    test_tizentube_proxy_live(us_buf)
    test_abandons("youtube", ROOT / "scripts/tizentube-proxy.js")
    test_built_wgts(args.dossier)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
