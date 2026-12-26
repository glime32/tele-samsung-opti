#!/usr/bin/env python3
"""Construit les 7 paquets .wgt optimisés à partir des .wgt d'origine.

Chaque modification vérifie son ancre exacte et s'arrête en erreur si une
nouvelle version en amont a changé la structure, au lieu de deviner.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
USERSCRIPT_URL = "https://cdn.jsdelivr.net/npm/@foxreis/tizentube/dist/userScript.js"


def check_js(code: str, label: str) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(code)
        tmp = f.name
    try:
        subprocess.run(["node", "--check", tmp], check=True)
    finally:
        os.unlink(tmp)
    print(f"  node --check OK : {label}")


def strip_js_comments(code: str) -> str:
    """Retire commentaires JS et lignes vides sans casser chaînes ni regex."""
    out: list[str] = []
    i = 0
    n = len(code)
    prev_sig = ""
    prev_word = ""
    regex_prev = set("=(:,[!&|?{};+~^-*%<>")
    regex_words = {
        "return", "case", "typeof", "void", "delete", "throw",
        "in", "instanceof", "of", "new", "yield", "await", "else", "do",
    }
    while i < n:
        ch = code[i]
        # Chaînes / template literals
        if ch in ('"', "'", "`"):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = code[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(code[i + 1])
                    i += 2
                    continue
                i += 1
                if c == quote:
                    break
            prev_sig = quote
            prev_word = ""
            continue
        # Commentaire ligne //
        if ch == "/" and i + 1 < n and code[i + 1] == "/":
            i += 2
            while i < n and code[i] != "\n":
                i += 1
            continue
        # Commentaire bloc /* ... */
        if ch == "/" and i + 1 < n and code[i + 1] == "*":
            i += 2
            while i + 1 < n and not (code[i] == "*" and code[i + 1] == "/"):
                i += 1
            i += 2
            out.append(" ")
            continue
        # Littéral regex /.../
        if ch == "/" and (not prev_sig or prev_sig in regex_prev or prev_word in regex_words):
            out.append(ch)
            i += 1
            in_class = False
            while i < n:
                c = code[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(code[i + 1])
                    i += 2
                    continue
                if c == "[":
                    in_class = True
                elif c == "]":
                    in_class = False
                elif c == "/" and not in_class:
                    i += 1
                    break
                elif c == "\n":
                    i += 1
                    break
                i += 1
            prev_sig = "/"
            prev_word = ""
            continue
        # Identifiant / mot-clé
        if ch.isalpha() or ch in ("_", "$"):
            j = i + 1
            while j < n and (code[j].isalnum() or code[j] in ("_", "$")):
                j += 1
            word = code[i:j]
            out.append(word)
            prev_word = word
            prev_sig = word[-1]
            i = j
            continue
        out.append(ch)
        if not ch.isspace():
            prev_sig = ch
            prev_word = ""
        i += 1
    lines = [ln.strip() for ln in "".join(out).split("\n")]
    return "\n".join(ln for ln in lines if ln) + "\n"


def strip_css_comments(css: str) -> str:
    css = re.sub(r"/\*[\s\S]*?\*/", "", css)
    lines = [ln.strip() for ln in css.split("\n")]
    return "\n".join(ln for ln in lines if ln) + "\n"


def require_replace(text: str, old: str, new: str, label: str) -> str:
    if old not in text:
        raise RuntimeError(f"Ancre introuvable ({label}) : {old[:80]!r}")
    return text.replace(old, new, 1)


def extract_balanced_object(s: str, open_brace_idx: int) -> tuple[str, int]:
    if s[open_brace_idx] != "{":
        raise RuntimeError("Index d'ouverture invalide pour objet JS")
    depth = 0
    in_str: str | None = None
    esc = False
    for idx in range(open_brace_idx, len(s)):
        ch = s[idx]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch in ('"', "'", "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return s[open_brace_idx : idx + 1], idx + 1
    raise RuntimeError("Accolades déséquilibrées dans le script JS")


def strip_aerotizen_locales(js: str) -> str:
    anchor = "o={ar:{name:"
    i0 = js.find(anchor)
    if i0 == -1:
        raise RuntimeError("Table de langues AeroTizen introuvable")
    obj, end = extract_balanced_object(js, i0 + 2)

    entries: dict[str, str] = {}
    depth = 0
    in_str: str | None = None
    esc = False
    start = 1
    for idx in range(1, len(obj) - 1):
        ch = obj[idx]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch in ('"', "'", "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            elif ch == "," and depth == 0:
                piece = obj[start:idx]
                key = piece.split(":", 1)[0].strip().strip("\"'")
                entries[key] = piece
                start = idx + 1
    last_piece = obj[start : len(obj) - 1]
    entries[last_piece.split(":", 1)[0].strip().strip("\"'")] = last_piece

    if "fr" not in entries or "en" not in entries:
        raise RuntimeError("Langues fr/en introuvables dans AeroTizen")

    lean = "o={" + entries["en"] + "," + entries["fr"] + "}"
    print(f"  AeroTizen langues : {len(entries)} -> 2 (en, fr) (-{len(obj) - len(lean) + 2:,} o)")
    return js[:i0] + lean + js[end:]


def patch_aerotizen(src: Path, dst: Path) -> None:
    print(f"[AeroTizen] {src.name} -> {dst.name}")
    diag_stub = (SCRIPTS_DIR / "aerotizen-diag-stub.js").read_text(encoding="utf-8")
    check_js(diag_stub, "AeroTizen/js/launcher-diagnostics.js")

    keep_fonts = {
        "fonts/googlesans/googlesans-latin-5.woff2",
        "fonts/googlesans/googlesans-latin-ext-4.woff2",
        "fonts/googlesans/OFL.txt",
    }

    old_links = """    <link rel="stylesheet" href="css/theme-classic.css" />
    <link rel="stylesheet" href="css/theme-glass.css" />
    <link rel="stylesheet" href="css/fonts.css" />
    <link rel="stylesheet" href="css/theme-pop.css" />
    <link rel="stylesheet" href="css/theme-frost.css" />
    <link rel="stylesheet" href="css/theme-gloss.css" />
    <link rel="stylesheet" href="css/theme-amethyst.css" />
    <link rel="stylesheet" href="css/theme-mint.css" />
    <link rel="stylesheet" href="css/theme-halo.css" />
    <link rel="stylesheet" href="css/motion.css" />
    <link rel="stylesheet" href="css/base.css" />
    <link rel="stylesheet" href="js/launcher-ui.css" />"""

    lazy_links = """    <link rel="stylesheet" href="css/theme-classic.css" />
    <link rel="stylesheet" href="css/fonts.css" />
    <link rel="stylesheet" href="css/motion.css" />
    <link rel="stylesheet" href="css/base.css" />
    <link rel="stylesheet" href="js/launcher-ui.css" />
    <script>
      (function () {
        var loaded = { classic: true };
        function ensureTheme(name) {
          if (!name || loaded[name]) return;
          loaded[name] = true;
          var link = document.createElement('link');
          link.rel = 'stylesheet';
          link.href = 'css/theme-' + name + '.css';
          document.head.appendChild(link);
        }
        document.addEventListener('DOMContentLoaded', function () {
          ensureTheme(document.body.getAttribute('data-theme'));
          new MutationObserver(function () {
            ensureTheme(document.body.getAttribute('data-theme'));
          }).observe(document.body, { attributes: true, attributeFilter: ['data-theme'] });
        });
      })();
    </script>"""

    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            name = item.filename
            if name in ("signature1.xml", "author-signature.xml"):
                continue
            if name.startswith("assets/weather/") and name.endswith(".jpg"):
                continue
            if name.startswith("fonts/") and name not in keep_fonts:
                continue
            data = zin.read(name)

            if name == "index.html":
                html = require_replace(data.decode("utf-8"), old_links, lazy_links, "AeroTizen index.html")
                data = html.encode("utf-8")

            elif name == "css/fonts.css":
                blocks = [
                    "@font-face" + blk.strip()
                    for blk in data.decode("utf-8").split("@font-face")
                    if "googlesans-latin" in blk
                ]
                assert len(blocks) == 2, f"Attendu 2 blocs Google Sans latin, trouvé {len(blocks)}"
                data = strip_css_comments("\n".join(blocks)).encode("utf-8")

            elif name == "css/theme-classic.css":
                css = data.decode("utf-8")
                css = require_replace(
                    css,
                    "--home-card-focus-shadow: 0 0 0 4px var(--bg), 0 0 0 9px var(--focus), 0 18px 40px rgba(0, 0, 0, 0.6);",
                    "--home-card-focus-shadow: 0 0 0 3px var(--bg), 0 0 0 8px var(--focus);",
                    "AeroTizen focus-shadow",
                )
                css = require_replace(
                    css,
                    "--home-card-move-shadow: 0 0 0 4px var(--bg), 0 0 0 9px var(--focus), 0 28px 50px rgba(0, 0, 0, 0.7);",
                    "--home-card-move-shadow: 0 0 0 3px var(--bg), 0 0 0 8px #ffd34f;",
                    "AeroTizen move-shadow",
                )
                for tok in (
                    "--app-label-shadow",
                    "--settings-slider-thumb-shadow",
                    "--wallpaper-label-shadow",
                    "--clock-shadow",
                    "--clock-minimal-shadow",
                    "--clock-bold-shadow",
                    "--home-section-heading-shadow",
                    "--reorder-shadow",
                    "--settings-shadow",
                    "--toast-shadow",
                    "--continue-badge-shadow",
                    "--continue-artwork-mark-shadow",
                ):
                    css = re.sub(rf"({re.escape(tok)}\s*:\s*)[^;]+;", r"\1none;", css)
                data = strip_css_comments(css).encode("utf-8")

            elif name == "js/launcher-ui.css":
                css = data.decode("utf-8")
                # Backport PR #554 : ne plus hériter --home-offset sur toutes les cartes
                css = require_replace(
                    css,
                    "transform:translate3d(0, var(--home-offset), 0);",
                    "",
                    "AeroTizen PR #554 css",
                )
                css = re.sub(r"transition\s*:[^;}]+;?", "", css)
                css = re.sub(r"will-change\s*:[^;}]+;?", "", css)
                css = re.sub(r"filter\s*:\s*blur\([^)]+\)[^;}]*;?", "", css)
                css = css.replace("transform:translateZ(0) var(--home-card-focus-transform,scale(1.035))", "transform:none")
                css = css.replace("transform:translateY(-4px)scale(1.035)", "transform:none")
                css = require_replace(css, ".-ZNFrG_home{", ".-ZNFrG_home{contain:layout style;", "AeroTizen home tile")
                css = require_replace(css, ".-ZNFrG_choice{", ".-ZNFrG_choice{contain:layout style;", "AeroTizen choice tile")
                data = strip_css_comments(css).encode("utf-8")

            elif name == "js/launcher-diagnostics.js":
                data = diag_stub.encode("utf-8")

            elif name == "js/launcher-ui.js":
                js = data.decode("utf-8")
                js = strip_aerotizen_locales(js)
                # Backport commit #481 : cacher getAppMetaData et ignorer les paquets cachés (1111 ms -> 3 ms)
                old_cw = (
                    "Lf=({catalog:e,runtime:t,createRequest:n,now:r})=>{let i=new Map,a=0,o=!1,"
                    "s=()=>{let e=[...i];i.clear(),e.forEach(([e,t])=>{t();try{e.abort()}catch(e){}})};"
                    "return{discover(n){if(o)return[];let r=Object.create(null);n.forEach(e=>{"
                    "let n=e.packageId||e.id,i=r[n]||(r[n]={apps:[],supported:!1});i.apps.push(e);"
                    "try{var a,o;let n=(a=t.tizen)==null||(a=a.application)==null||(o=a.getAppMetaData)==null?void 0:o.call(a,e.id);"
                    "Array.isArray(n)&&(i.supported=i.supported||n.some(Ff))}catch(e){}});"
                )
                new_cw = (
                    "Lf=({catalog:e,runtime:t,createRequest:n,now:r})=>{let i=new Map,__cwC=new Map,a=0,o=!1,"
                    "s=()=>{let e=[...i];i.clear(),e.forEach(([e,t])=>{t();try{e.abort()}catch(e){}})};"
                    "return{discover(n){if(o)return[];let r=Object.create(null),__vis=new Set;"
                    "n.forEach(e=>{let p=e.packageId||e.id,g=r[p]||(r[p]={apps:[],supported:!1});g.apps.push(e);"
                    "if(e.show!==!1&&e.name&&!t.config.HIDDEN_APPS.test(e.id))__vis.add(p);});"
                    "__vis.forEach(p=>{let g=r[p];for(let e of g.apps){if(g.supported)break;"
                    "if(__cwC.has(e.id)){if(__cwC.get(e.id))g.supported=!0;continue}"
                    "try{var a,b;let m=(a=t.tizen)==null||(a=a.application)==null||(b=a.getAppMetaData)==null?void 0:b.call(a,e.id);"
                    "if(Array.isArray(m)){let ok=m.some(Ff);__cwC.set(e.id,ok);if(ok)g.supported=!0}}catch(e){}}});"
                )
                js = require_replace(js, old_cw, new_cw, "AeroTizen #481 getAppMetaData cache")
                # Backport PR #550 : ne notifier le slider Réglages que quand il gagne/perd le focus (68 ms -> 6 ms)
                js = require_replace(
                    js,
                    "return yc({isActive:()=>t&&i.getSnapshot()===n,subscribe:i.subscribe,onCancel:o.reset,",
                    "return yc({isActive:()=>t&&i.getSnapshot()===n,subscribe:l=>{let w=i.getSnapshot()===n;return i.subscribe(()=>{let c=i.getSnapshot()===n;c!==w&&(w=c,l())})},onCancel:o.reset,",
                    "AeroTizen PR #550 slider subscribe",
                )
                # Backport PR #554 : poser transform directement sur .rows au lieu de --home-offset hérité
                js = require_replace(
                    js,
                    'style:{"--home-offset":-c+`px`,"--apps-end-offset":o+`px`}',
                    'style:y===`offset`?{transform:`translate3d(0,`+-c+`px,0)`}:void 0',
                    "AeroTizen PR #554 rows transform",
                )
                js = require_replace(
                    js,
                    'controlKey:`back-to-top`,className:au.backToTop,',
                    'controlKey:`back-to-top`,className:au.backToTop,style:{"--apps-end-offset":o+`px`},',
                    "AeroTizen PR #554 back-to-top",
                )
                # Espacer le sondage HDMI matériel de 5 s à 60 s (rafraîchit toujours au retour)
                js = require_replace(js, "jm=8e3,Mm=5e3,Nm=4", "jm=8e3,Mm=6e4,Nm=4", "AeroTizen HDMI poll")
                # Mettre en cache RAM le mode Native Home (60 s) pour lancer les applis en 0 ms
                old_m = (
                    "m=t=>{let r=n==null?void 0:n.filesystem;if(!r){t(!1);return}"
                    "let i=u(()=>e.clearTimeout(o)),a=e=>i.finish(()=>t(e)),o=e.setTimeout(()=>a(!1),pf);"
                    "try{r.resolve(df,e=>{if(i.active())try{if(!(e.fileSize>0&&e.fileSize<=ff)){a(!1);return}"
                    "e.readAsText(e=>{if(!i.active())return;let t=!1;try{t=Of(JSON.parse(e))}catch(e){}a(t)},"
                    "()=>a(!1),`UTF-8`)}catch(e){a(!1)}},()=>a(!1),`r`)}catch(e){a(!1)}}"
                )
                new_m = (
                    "__atNC=null,__atNAt=0,m=t=>{if(__atNC!==null&&Date.now()-__atNAt<6e4){t(__atNC);return}"
                    "let r=n==null?void 0:n.filesystem;if(!r){t(!1);return}"
                    "let i=u(()=>e.clearTimeout(o)),a=e=>{__atNC=!!e;__atNAt=Date.now();i.finish(()=>t(e))},o=e.setTimeout(()=>a(!1),pf);"
                    "try{r.resolve(df,e=>{if(i.active())try{if(!(e.fileSize>0&&e.fileSize<=ff)){a(!1);return}"
                    "e.readAsText(e=>{if(!i.active())return;let t=!1;try{t=Of(JSON.parse(e))}catch(e){}a(t)},"
                    "()=>a(!1),`UTF-8`)}catch(e){a(!1)}},()=>a(!1),`r`)}catch(e){a(!1)}}"
                )
                js = require_replace(js, old_m, new_m, "AeroTizen prepareAppLaunch cache")
                js = require_replace(
                    js,
                    "!a&&n&&(t.homewatch.request?t.homewatch.request(of.home):f(of.home))",
                    "!a&&n&&__atNC!==!0&&(t.homewatch.request?t.homewatch.request(of.home):f(of.home))",
                    "AeroTizen skip native resume HTTP",
                )
                js = require_replace(
                    js,
                    "return{commands:{resume:p,suspendForExternal:_,prepareAppLaunch(",
                    "e.setTimeout(()=>m(()=>{}),0);return{commands:{resume:p,suspendForExternal:_,prepareAppLaunch(",
                    "AeroTizen prewarm native cache",
                )
                # Retirer le grand bandeau « Bonjour. / Bonsoir. » en mode Cinéma pour garder les applis et la TNT à l'écran
                js = require_replace(
                    js,
                    "children:[F(lc,{env:t}),a.map(o)]",
                    "children:a.map(o)",
                    "AeroTizen remove greeting banner",
                )
                check_js(js, "AeroTizen/js/launcher-ui.js")
                data = js.encode("utf-8")

            elif name.startswith("service/") and name.endswith(".js"):
                cleaned = strip_js_comments(data.decode("utf-8"))
                check_js(cleaned, f"AeroTizen/{name}")
                data = cleaned.encode("utf-8")

            elif name == "config.xml":
                ET.fromstring(data.decode("utf-8"))

            zout.writestr(item, data)

    print(f"  OK : {src.stat().st_size:,} -> {dst.stat().st_size:,} o")


def load_userscript(path: Path | None) -> str:
    if path and path.is_file():
        return path.read_text(encoding="utf-8")
    print(f"  Téléchargement de userScript.js depuis {USERSCRIPT_URL} ...")
    with urllib.request.urlopen(USERSCRIPT_URL, timeout=20) as resp:
        return resp.read().decode("utf-8")


def optimize_tizentube_userscript(us: str) -> str:
    orig_len = len(us)
    start_i18n = us.index("var ba,va,fa={")
    end_i18n = us.index(";va=(null===(ba=window)")
    i18n_block = us[start_i18n:end_i18n]

    en_obj, _ = extract_balanced_object(i18n_block, i18n_block.index(",ya={") + 4)
    fr_obj, _ = extract_balanced_object(i18n_block, i18n_block.index("fr:{translation:{") + len("fr:{translation:"))
    lean_i18n = f"var ba,va,ya={en_obj},Ea={{en:{{translation:ya}},fr:{{translation:{fr_obj}}}}}"
    us = us[:start_i18n] + lean_i18n + us[end_i18n:]
    print(f"  TizenTube langues : 32 -> 2 (en, fr) (-{orig_len - len(us):,} o)")

    for old, new in (
        ("enableDeArrow:!0,", "enableDeArrow:!1,"),
        ("enablePreviews:!0,", "enablePreviews:!1,"),
        ("showWelcomeToast:!0,", "showWelcomeToast:!1,"),
        ("enableYouThereRenderer:!0,", "enableYouThereRenderer:!1,"),
        ("enablePaidPromotionOverlay:!0,", "enablePaidPromotionOverlay:!1,"),
        ("enableUpdater:!0,", "enableUpdater:!1,"),
    ):
        us = require_replace(us, old, new, f"TizenTube default {old}")

    us = require_replace(
        us,
        "window.tectonicConfig.featureSwitches.enableCaptionsPersistence=!0}catch(e){}",
        "window.tectonicConfig.featureSwitches.enableCaptionsPersistence=!0}catch(e){}"
        "else try{if(window.tectonicConfig&&window.tectonicConfig.featureSwitches){"
        "window.tectonicConfig.featureSwitches.enableAnimations=!1,"
        "window.tectonicConfig.featureSwitches.enableOnScrollLinearAnimation=!1,"
        "window.tectonicConfig.featureSwitches.enableListAnimations=!1}}catch(e){}",
        "TizenTube tectonicConfig",
    )

    # Retirer le console.log dans la boucle chaude JSON.parse et console.info à chaque touche télécommande
    us = require_replace(
        us,
        "if(null!=e&&null!==(t=e.playbackContext)&&void 0!==t&&t.contentPlaybackContext&&console.log(e.playbackContext.contentPlaybackContext),",
        "if(",
        "TizenTube JSON.parse console.log",
    )
    us = require_replace(
        us,
        'if(console.info("Key event:",e.type,e.keyCode,e.keyCode,e.defaultPrevented),e.keyCode in Vo)',
        'if(e.keyCode in Vo)',
        "TizenTube keydown console.info",
    )
    # Backport PR #816 : les touches Volume/Muet ne réveillent pas l'écran en mode écran éteint
    us = require_replace(
        us,
        "if(window.screenTurnedOffAt&&Date.now()-window.screenTurnedOffAt>1e3)",
        "if(![173,174,175,447,448,449].includes(e.keyCode)&&window.screenTurnedOffAt&&Date.now()-window.screenTurnedOffAt>1e3)",
        "TizenTube PR #816 volume keys",
    )
    # Backport PR #818 : correctif MediaSource.isTypeSupported pour formats 4K 60fps dans Cobalt
    mse_patch = (
        "(function(){try{if(!window.MediaSource||!MediaSource.isTypeSupported||window.__ttMsePatched)return;"
        "window.__ttMsePatched=!0;var orig=MediaSource.isTypeSupported.bind(MediaSource),"
        "lim={width:7680,height:4320,framerate:60,bitrate:2e8};"
        "MediaSource.isTypeSupported=function(t){try{var s=String(t).split(';'),b=s[0];"
        "for(var i=1;i<s.length;i++){var p=s[i].trim();if(p.toLowerCase().indexOf('codecs=')===0)b+='; '+p;"
        "var kv=p.split('='),k=kv[0].toLowerCase(),v=parseFloat(kv[1]);"
        "if(Object.prototype.hasOwnProperty.call(lim,k)&&!isNaN(v)&&v>lim[k])return!1}"
        "return orig(b)}catch(e){return orig(t)}}}catch(e){}})();"
    )
    us = mse_patch + us

    old_filter = (
        "e.contents.tvBrowseRenderer.content.tvSurfaceContentRenderer.content.sectionListRenderer.contents="
        "e.contents.tvBrowseRenderer.content.tvSurfaceContentRenderer.content.sectionListRenderer.contents.filter(e=>!e.adSlotRenderer);"
    )
    new_filter = (
        "var __ttIsPromo=function(x){return !x||!!(x.adSlotRenderer||x.tvMastheadRenderer||x.carouselHeaderRenderer||x.statementBannerRenderer||x.bannerPromoRenderer||x.primetimePromoRenderer||x.mealbarPromoRenderer||x.brandVideoSingletonRenderer||x.adPlacementRenderer||x.promotedSparklesWebRenderer);};"
        "var __ttSurf=e.contents.tvBrowseRenderer.content.tvSurfaceContentRenderer;"
        "if(__ttSurf.header&&__ttIsPromo(__ttSurf.header)){__ttSurf.header=null;}"
        "__ttSurf.content.sectionListRenderer.contents=__ttSurf.content.sectionListRenderer.contents.filter(function(x){return !__ttIsPromo(x);});"
    )
    us = require_replace(us, old_filter, new_filter, "TizenTube home filter")

    us = require_replace(
        us,
        "C.shelfRenderer.content.horizontalListRenderer.items=C.shelfRenderer.content.horizontalListRenderer.items.filter(e=>!e.adSlotRenderer)",
        "C.shelfRenderer.content.horizontalListRenderer.items=C.shelfRenderer.content.horizontalListRenderer.items.filter(function(x){return !__ttIsPromo(x);})",
        "TizenTube shelf filter",
    )

    old_end = "if(null!=e&&null!==(a=e.contents)&&void 0!==a&&null!==(a=a.tvBrowseRenderer)"
    cont_patch = (
        "if(f&&e&&e.continuationContents&&e.continuationContents.sectionListContinuation&&Array.isArray(e.continuationContents.sectionListContinuation.contents)){"
        "var __ttIsP2=function(x){return !x||!!(x.adSlotRenderer||x.tvMastheadRenderer||x.carouselHeaderRenderer||x.statementBannerRenderer||x.bannerPromoRenderer||x.primetimePromoRenderer||x.mealbarPromoRenderer||x.brandVideoSingletonRenderer||x.adPlacementRenderer||x.promotedSparklesWebRenderer);};"
        "e.continuationContents.sectionListContinuation.contents=e.continuationContents.sectionListContinuation.contents.filter(function(x){return !__ttIsP2(x);});"
        "e.continuationContents.sectionListContinuation.contents.forEach(function(c){if(c&&c.shelfRenderer&&c.shelfRenderer.content&&c.shelfRenderer.content.horizontalListRenderer&&Array.isArray(c.shelfRenderer.content.horizontalListRenderer.items)){c.shelfRenderer.content.horizontalListRenderer.items=c.shelfRenderer.content.horizontalListRenderer.items.filter(function(x){return !__ttIsP2(x);});}});"
        "}"
    )
    us = require_replace(us, old_end, cont_patch + old_end, "TizenTube continuation filter")
    check_js(us, "TizenTube/service/dist/userScript.js")
    return us


def patch_tizentube(src: Path, dst: Path, userscript_path: Path | None, tv_ip: str | None) -> None:
    print(f"[TizenTube] {src.name} -> {dst.name}")
    fast_index = strip_js_comments((SCRIPTS_DIR / "tizentube-proxy.js").read_text(encoding="utf-8"))
    check_js(fast_index, "TizenTube/service/dist/index.js")
    us = optimize_tizentube_userscript(load_userscript(userscript_path))

    with zipfile.ZipFile(src, "r") as zin:
        legacy = zin.read("service/dist/index.js").decode("utf-8")

    legacy = require_replace(
        legacy,
        "  function createHostCertificate(hostname) {\n    var keys = forge.pki.rsa.generateKeyPair(2048);",
        """  function createHostCertificate(hostname) {
    var cacheFile = '/home/owner/share/tizentube-host-' + hostname + '.json';
    try {
      if (fs.existsSync(cacheFile)) {
        var cached = JSON.parse(fs.readFileSync(cacheFile, 'utf8'));
        if (cached && cached.key && cached.cert && cached.caSerial === caCertificate.serialNumber && cached.expiresAt > Date.now() + 7 * 86400000) {
          return { key: cached.key, cert: cached.cert };
        }
      }
    } catch (e) {}
    var keys = forge.pki.rsa.generateKeyPair(2048);""",
        "TizenTube legacy cert read",
    )
    legacy = require_replace(
        legacy,
        """    certificate.sign(caPrivateKey, forge.md.sha256.create());
    return {
      key: forge.pki.privateKeyToPem(keys.privateKey),
      cert: forge.pki.certificateToPem(certificate) + forge.pki.certificateToPem(caCertificate)
    };
  }""",
        """    certificate.sign(caPrivateKey, forge.md.sha256.create());
    var result = {
      key: forge.pki.privateKeyToPem(keys.privateKey),
      cert: forge.pki.certificateToPem(certificate) + forge.pki.certificateToPem(caCertificate)
    };
    try {
      fs.writeFileSync(cacheFile, JSON.stringify({
        caSerial: caCertificate.serialNumber,
        expiresAt: certificate.validity.notAfter.getTime(),
        key: result.key,
        cert: result.cert
      }));
    } catch (e) {}
    return result;
  }""",
        "TizenTube legacy cert write",
    )
    legacy = require_replace(
        legacy,
        "  var ytCertWWW = createHostCertificate('www.youtube.com');\n  var ytCert = createHostCertificate('youtube.com');",
        """  var ytCertWWW = createHostCertificate('www.youtube.com');
  var ytCert = createHostCertificate('youtube.com');
  var ytHttpsMod = parseInt(process.version.split('.')[0].replace('v', '')) >= 13 ? ogHttps : https;
  var ytKeepAliveAgent = ytHttpsMod.Agent ? new ytHttpsMod.Agent({ keepAlive: true, maxSockets: 16, keepAliveMsecs: 30000 }) : undefined;
  var localUserScriptBuf = null;
  try { localUserScriptBuf = fs.readFileSync(__dirname + '/userScript.js'); } catch (e) {}""",
        "TizenTube legacy agent & script",
    )
    legacy = require_replace(
        legacy,
        """      var httpServer = http.createServer(function (request, response) {
        var isTvPath = request.url === '/tv' || request.url.startsWith('/tv?');
        var reqHeaders = Object.assign({}, request.headers);
        if (isTvPath) reqHeaders['accept-encoding'] = 'identity';
        var httpsModule = parseInt(process.version.split('.')[0].replace('v', '')) >= 13 ? ogHttps : https;
        var targetRequest = httpsModule.request({
          hostname,
          port,
          method: request.method,
          path: request.url,
          headers: reqHeaders,
          servername: hostname,
          rejectUnauthorized: true,
          maxHeaderSize: 1024 * 1024
        },""",
        """      var httpServer = http.createServer(function (request, response) {
        if (localUserScriptBuf && (request.url === '/__tt_userscript.js' || request.url.startsWith('/__tt_userscript.js?'))) {
          response.writeHead(200, { 'content-type': 'application/javascript; charset=utf-8', 'content-length': localUserScriptBuf.length, 'cache-control': 'public, max-age=86400', 'connection': 'close' });
          return response.end(localUserScriptBuf);
        }
        var isTvPath = request.url === '/tv' || request.url.startsWith('/tv?');
        var reqHeaders = Object.assign({}, request.headers);
        if (isTvPath) reqHeaders['accept-encoding'] = 'identity';
        var httpsModule = ytHttpsMod;
        var targetRequest = httpsModule.request({
          hostname,
          port,
          method: request.method,
          path: request.url,
          headers: reqHeaders,
          servername: hostname,
          rejectUnauthorized: true,
          agent: ytKeepAliveAgent,
          maxHeaderSize: 1024 * 1024
        },""",
        "TizenTube legacy mitm",
    )
    legacy = require_replace(
        legacy,
        """body = body.replace('</body>', `<script src="https://cdn.jsdelivr.net/npm/@foxreis/tizentube/dist/userScript.js?ver=${Date.now()}"></script></body>`);""",
        """body = body.replace('</body>', localUserScriptBuf ? '<script src="/__tt_userscript.js"></script></body>' : `<script src="https://cdn.jsdelivr.net/npm/@foxreis/tizentube/dist/userScript.js?ver=${Date.now()}"></script></body>`);""",
        "TizenTube legacy inject",
    )
    legacy = require_replace(
        legacy,
        "        request.pipe(targetRequest);\n      });\n      httpServer.emit(",
        "        response.on('close', function () { if (!response.finished) targetRequest.destroy(); });\n        request.pipe(targetRequest);\n      });\n      httpServer.emit(",
        "TizenTube legacy abandon",
    )
    # Backport PR #808 dans legacy.js : restreindre le proxy à la télé elle-même
    legacy = require_replace(
        legacy,
        "  proxyServer.listen(proxyPort, '0.0.0.0');",
        "  proxyServer.on('connection', function (s) { var r = s.remoteAddress || '', l = s.localAddress || ''; if (r !== l && !/^127\\./.test(r) && r !== '::1' && r !== '::ffff:127.0.0.1') s.destroy(); });\n  proxyServer.listen(proxyPort, '0.0.0.0');",
        "TizenTube legacy PR #808",
    )
    legacy_raw_before = len(legacy)
    legacy_stripped = strip_js_comments(legacy)
    # Ne garde la version sans commentaires que si node --check valide (sécurité absolue)
    check_js(legacy_stripped, f"TizenTube/service/dist/legacy.js ({legacy_raw_before:,} -> {len(legacy_stripped):,} o)")
    legacy = legacy_stripped

    # Fichiers de dev jamais exécutés par Tizen (seul service/dist/* tourne)
    unused_dev = {
        "service/babel.config.json",
        "service/build-service.js",
        "service/index.js",
        "service/package-lock.json",
        "service/package.json",
    }

    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            name = item.filename
            if name in ("signature1.xml", "author-signature.xml") or name in unused_dev or name.startswith("service/utils/"):
                continue
            data = zin.read(name)
            if name == "service/dist/index.js":
                zout.writestr("service/dist/index.js", fast_index.encode("utf-8"))
                zout.writestr("service/dist/legacy.js", legacy.encode("utf-8"))
                continue
            if name == "config.xml":
                cfg = data.decode("utf-8")
                if tv_ip:
                    cfg = re.sub(r"--proxy=http://[^:\s\"]+:8101", f"--proxy=http://{tv_ip}:8101", cfg)
                ET.fromstring(cfg)
                data = cfg.encode("utf-8")
            zout.writestr(item, data)
        zout.writestr("service/dist/userScript.js", us.encode("utf-8"))

    print(f"  OK : {src.stat().st_size:,} -> {dst.stat().st_size:,} o")


def patch_stremcompat(src: Path, dst: Path) -> None:
    print(f"[StremCompat] {src.name} -> {dst.name}")
    saved_js = 0
    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            name = item.filename
            if name in ("signature1.xml", "author-signature.xml"):
                continue
            # Garder uniquement fr.json côté serveur (l'anglais est intégré)
            if name.startswith("service/lang/") and name != "service/lang/fr.json":
                continue
            data = zin.read(name)
            if name == "config.xml":
                cfg = require_replace(
                    data.decode("utf-8"),
                    'background-support="enable"',
                    'background-support="disable"',
                    "StremCompat background-support",
                )
                ET.fromstring(cfg)
                data = cfg.encode("utf-8")
            elif name == "service/main.js":
                js = require_replace(
                    data.decode("utf-8"),
                    "var IDLE_LIMIT_MS = 90000;",
                    "var IDLE_LIMIT_MS = 30000;",
                    "StremCompat IDLE_LIMIT_MS",
                )
                js = strip_js_comments(js)
                check_js(js, "StremCompat/service/main.js")
                data = js.encode("utf-8")
            elif name == "service/server/proxy.js":
                px = data.decode("utf-8")
                px = require_replace(
                    px,
                    "var MAX_HOPS = 6;",
                    "var PROXY_AGENTS = { 'http:': new http.Agent({ keepAlive: true, maxSockets: 8, maxFreeSockets: 4 }), 'https:': new https.Agent({ keepAlive: true, maxSockets: 8, maxFreeSockets: 4 }) };\nvar MAX_HOPS = 6;",
                    "StremCompat proxy keepAlive agents",
                )
                px = require_replace(
                    px,
                    "      method: 'GET',\n      headers: requestHeaders(asked, custom)\n    },",
                    "      method: 'GET',\n      agent: PROXY_AGENTS[target.protocol],\n      headers: requestHeaders(asked, custom)\n    },",
                    "StremCompat readRange agent",
                )
                px = require_replace(
                    px,
                    "      method: transfer.method === 'HEAD' ? 'HEAD' : 'GET',\n      headers: requestHeaders(transfer, custom)\n    },",
                    "      method: transfer.method === 'HEAD' ? 'HEAD' : 'GET',\n      agent: PROXY_AGENTS[target.protocol],\n      headers: requestHeaders(transfer, custom)\n    },",
                    "StremCompat follow agent",
                )
                px = require_replace(
                    px,
                    "  transfer.res.writeHead(upstream.statusCode, headers);",
                    "  try { if (transfer.res.socket) transfer.res.socket.setNoDelay(true); } catch (e) {}\n  transfer.res.writeHead(upstream.statusCode, headers);",
                    "StremCompat sendBytes setNoDelay",
                )
                px = strip_js_comments(px)
                check_js(px, "StremCompat/service/server/proxy.js")
                data = px.encode("utf-8")
            elif name.startswith("service/") and name.endswith(".js"):
                raw = data.decode("utf-8")
                cleaned = strip_js_comments(raw)
                saved_js += len(raw) - len(cleaned)
                data = cleaned.encode("utf-8")
            elif name == "index.html":
                h = data.decode("utf-8")
                h = require_replace(
                    h,
                    "return lsRaw('uiLook', '') === 'light' || (!lsRaw('uiLook', '') && PROFILE_LOW_MEMORY)\n    ? 'light'\n    : 'standard';",
                    "return lsRaw('uiLook', '') === 'standard' ? 'standard' : 'light';",
                    "StremCompat uiLook default",
                )
                h = require_replace(
                    h,
                    "return (TV_PROFILE.discoverCap || 80) < 80 ? 80 : 200;",
                    "return 80;",
                    "StremCompat discoverMax default",
                )
                data = h.encode("utf-8")
            zout.writestr(item, data)
    print(f"  StremCompat service/*.js commentaires retirés : -{saved_js:,} o")
    print(f"  OK : {src.stat().st_size:,} -> {dst.stat().st_size:,} o")


def patch_moonlight(src: Path, dst: Path) -> None:
    print(f"[Moonlight] {src.name} -> {dst.name}")
    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            name = item.filename
            if name in ("signature1.xml", "author-signature.xml"):
                continue
            data = zin.read(name)
            if name == "config.xml":
                cfg = data.decode("utf-8")
                cfg = require_replace(cfg, 'on-boot="true" auto-restart="true"', 'on-boot="false" auto-restart="false"', "Moonlight on-boot")
                cfg = require_replace(cfg, 'background-support="enable"', 'background-support="disable"', "Moonlight background-support")
                ET.fromstring(cfg)
                data = cfg.encode("utf-8")
            zout.writestr(item, data)
    print(f"  OK : {src.stat().st_size:,} -> {dst.stat().st_size:,} o")


def patch_toolbox(src: Path, dst: Path) -> None:
    print(f"[TV Installer] {src.name} -> {dst.name}")
    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            name = item.filename
            if name in ("signature1.xml", "author-signature.xml"):
                continue
            data = zin.read(name)
            if name == "config.xml":
                cfg = data.decode("utf-8")
                cfg = cfg.replace('on-boot="true"', 'on-boot="false"').replace('auto-restart="true"', 'auto-restart="false"')
                cfg = require_replace(cfg, 'background-support="enable"', 'background-support="disable"', "Toolbox background-support")
                ET.fromstring(cfg)
                data = cfg.encode("utf-8")
            zout.writestr(item, data)
    print(f"  OK : {src.stat().st_size:,} -> {dst.stat().st_size:,} o")


def patch_homebrew(src: Path, dst: Path) -> None:
    print(f"[Tizen Homebrew] {src.name} -> {dst.name}")
    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            name = item.filename
            if name in ("signature1.xml", "author-signature.xml"):
                continue
            # Retirer la musique de fond WAV non compressée (1,62 Mo !)
            if name == "ui/dist/theme.wav":
                continue
            data = zin.read(name)
            if name == "config.xml":
                cfg = data.decode("utf-8")
                cfg = cfg.replace('on-boot="true"', 'on-boot="false"').replace('auto-restart="true"', 'auto-restart="false"')
                cfg = cfg.replace('background-support="enable"', 'background-support="disable"')
                ET.fromstring(cfg)
                data = cfg.encode("utf-8")
            elif name == "ui/dist/tv.html":
                tv = data.decode("utf-8")
                # Neutraliser l'initialisation WebAudio de theme.wav (évite une erreur 404 et le décodage PCM)
                tv = require_replace(
                    tv,
                    "he=window.AudioContext||window.webkitAudioContext",
                    "he=null",
                    "Homebrew disable theme.wav AudioContext",
                )
                data = tv.encode("utf-8")
            zout.writestr(item, data)
    print(f"  OK : {src.stat().st_size:,} -> {dst.stat().st_size:,} o")


def patch_twellie(src: Path, dst: Path) -> None:
    print(f"[Twellie] {src.name} -> {dst.name}")
    unused_langs = {"de", "es", "it", "nl", "pl", "pt-br", "ru", "sv", "tr", "uk"}
    unused_icons = {
        "assets/icon/apple-touch-icon.png",
        "assets/icon/favicon-16.png",
        "assets/icon/favicon-32.png",
        "assets/icon/favicon.ico",
        "assets/icon/icon_85_70.png",
        "assets/icon/icon_95_78.png",
        "assets/icon/icon_106_87.png",
        "assets/icon/icon_115_95.png",
    }
    saved_js = 0
    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            name = item.filename
            if name in ("signature1.xml", "author-signature.xml") or name in unused_icons:
                continue
            if name.startswith("lang/") and name[5:-3] in unused_langs:
                continue
            data = zin.read(name)
            if name == "index.html":
                html = data.decode("utf-8")
                for lang in unused_langs:
                    html = html.replace(f'  <script src="lang/{lang}.js"></script>\n', "")
                dup = '  <script src="core/scenes/channel-scene.js"></script>\n  <script src="core/scenes/channel-page-scene.js"></script>\n'
                html = require_replace(html, dup, '  <script src="core/scenes/channel-scene.js"></script>\n', "Twellie duplicate script")
                data = html.encode("utf-8")
            elif name == "core/config.js":
                js = data.decode("utf-8")
                js = require_replace(js, "language: 'en'", "language: 'fr'", "Twellie language")
                js = require_replace(js, "pageSize: 30", "pageSize: 20", "Twellie pageSize")
                js = strip_js_comments(js)
                check_js(js, "Twellie/core/config.js")
                data = js.encode("utf-8")
            elif name == "platform/player.js":
                js = data.decode("utf-8")
                old_buf = "av.setStreamingProperty('ADAPTIVE_INFO', 'STARTBITRATE=HIGHEST|SKIPBITRATE=LOWEST');"
                new_buf = (
                    old_buf
                    + "\n            av.setBufferingParam('PLAYER_BUFFER_FOR_PLAY', 'PLAYER_BUFFER_SIZE_IN_SECOND', 1);"
                    + "\n            av.setBufferingParam('PLAYER_BUFFER_FOR_RESUME', 'PLAYER_BUFFER_SIZE_IN_SECOND', 2);"
                )
                js = require_replace(js, old_buf, new_buf, "Twellie AVPlay buffer")
                js = strip_js_comments(js)
                check_js(js, "Twellie/platform/player.js")
                data = js.encode("utf-8")
            elif name.endswith(".js"):
                raw = data.decode("utf-8")
                cleaned = strip_js_comments(raw)
                saved_js += len(raw) - len(cleaned)
                data = cleaned.encode("utf-8")
            elif name == "ui/styles.css":
                css = data.decode("utf-8")
                css = re.sub(r"transition\s*:[^;}]+;?", "", css)
                css = re.sub(r"box-shadow\s*:[^;}]+;?", "", css)
                data = strip_css_comments(css).encode("utf-8")
            elif name == "config.xml":
                ET.fromstring(data.decode("utf-8"))
            zout.writestr(item, data)
    print(f"  Twellie JS commentaires retirés : -{saved_js:,} o")
    print(f"  OK : {src.stat().st_size:,} -> {dst.stat().st_size:,} o")


def main() -> int:
    ap = argparse.ArgumentParser(description="Patcher les paquets .wgt Tizen pour optimiser RAM, boot et latence.")
    ap.add_argument("--source", type=Path, default=ROOT / "sources", help="Dossier contenant les .wgt d'origine")
    ap.add_argument("--sortie", type=Path, default=ROOT / "construit", help="Dossier de sortie des .wgt optimisés")
    ap.add_argument("--userscript", type=Path, default=None, help="Fichier userScript.js local (sinon téléchargé depuis jsDelivr)")
    ap.add_argument("--tv-ip", type=str, default=None, help="Remplacer l'IP proxy LAN dans TizenTube (ex. 192.168.1.X)")
    args = ap.parse_args()

    args.sortie.mkdir(parents=True, exist_ok=True)
    built = 0

    targets = [
        ("aerotizen-launcher-3.9.0-tnt4.wgt", "aerotizen-launcher-3.9.0-tnt4-opti.wgt", patch_aerotizen),
        ("StremCompat-v4.9.3-Samsung.wgt", "StremCompat-v4.9.3-Samsung-opti.wgt", patch_stremcompat),
        ("Moonlight-v2.0.0-anime-remote.wgt", "Moonlight-v2.0.0-anime-remote-opti.wgt", patch_moonlight),
        ("tizen-toolbox-0ram.wgt", "tizen-toolbox-0ram-opti.wgt", patch_toolbox),
        ("tizen-homebrew-0ram.wgt", "tizen-homebrew-0ram-opti.wgt", patch_homebrew),
        ("Twellie-twitch.wgt", "Twellie-twitch-opti.wgt", patch_twellie),
    ]

    for src_name, dst_name, fn in targets:
        src = args.source / src_name
        if src.is_file():
            fn(src, args.sortie / dst_name)
            built += 1
        else:
            print(f"[Ignoré] absent : {src}")

    tt_src = args.source / "TizenTubeCobalt-black-lan.wgt"
    if not tt_src.is_file():
        tt_src = args.source / "TizenTubeCobalt.wgt"
    if tt_src.is_file():
        patch_tizentube(tt_src, args.sortie / "TizenTubeCobalt-black-lan-opti.wgt", args.userscript, args.tv_ip)
        built += 1
    else:
        print(f"[Ignoré] absent : {args.source / 'TizenTubeCobalt-black-lan.wgt'}")

    if built == 0:
        print("Aucun paquet .wgt trouvé dans", args.source, file=sys.stderr)
        return 1
    print(f"Terminé : {built} paquet(s) construits dans {args.sortie}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
