# tele-samsung-opti

Scripts Python et Node pour alléger les paquets `.wgt` installés sur une télé Samsung sous Tizen 9 (testé sur une QLED Q72D 2024 à 1 832 Mo de RAM) : moins de RAM en fond, lancements d'applis plus directs et moins de travail inutile sur le CPU ARMv7. [English version](README.en.md)

`tools/fabriquer.py` lit les paquets `.wgt` d'origine, modifie les fichiers directement à la source (pas de feuille CSS empilée par-dessus), vérifie la syntaxe JS (`node --check`) et XML, puis écrit les paquets optimisés. Si une version plus récente en amont a changé une ancre attendue, le script s'arrête au lieu de deviner.

## Ce qui est modifié dans chaque paquet

| Paquet | Modifications appliquées |
| --- | --- |
| **AeroTizen** (`DclHome001.Home`) | Mise en cache RAM (60 s) du mode *Native Home* dans `prepareAppLaunch()` (évite une lecture flash asynchrone avant chaque lancement d'appli) ; suppression de l'appel HTTP `/home` au retour en mode natif ; 11 langues inutiles retirées de `launcher-ui.js` (`-204 Ko`) ; `launcher-diagnostics.js` remplacé par un stub de 350 o (zéro écriture IndexedDB / XHR / flash à chaque appui sur Home) ; ombres floues, transitions et `will-change` retirés directement dans `theme-classic.css` et `launcher-ui.css` ; `contain: layout style` sur les tuiles ; chargement à la demande des 7 autres thèmes ; sondage HDMI passé de 5 s à 60 s ; photos météo mortes retirées (`3,5 Mo → 862 Ko`). |
| **TizenTube** (`xvvl3S1TT1.TizenTubeStandalone`) | Nouveau proxy pur Node de 8 Ko (`scripts/tizentube-proxy.js`) : une fois les 2 certificats hôtes en cache sur disque, ne charge plus les `3,7 Mo` d'Express, `node-forge`, `adbhost`, `chrome-remote-interface` ni le port `8100` (avec `legacy.js` en secours au premier démarrage) ; `SecureContext` OpenSSL précompilé et un seul `tls.Server`/`http.Server` réutilisé ; `https.Agent` en `keepAlive` + `TCP_NODELAY` ; coupure en `0 ms` des hôtes publicitaires au proxy (sans toucher à `s.youtube.com`) ; `userScript.js` allégé de 30 langues (`662 Ko → 408 Ko`) et servi depuis la RAM (`/__tt_userscript.js`) ; animations de listes/scroll coupées dans `window.tectonicConfig` ; `console.log` retiré du `JSON.parse` ; filtrage des bannières promo d'accueil (`header`, `tvMastheadRenderer`, `carouselHeaderRenderer`, `bannerPromoRenderer`, suites au scroll) ; aperçus vidéo auto, DeArrow et vérif de mise à jour désactivés par défaut (toujours modifiables dans les réglages). |
| **StremCompat** (`StrmCompat.App`) | `background-support="disable"` (0 Mo RAM à la fermeture) ; extinction du serveur Node après 30 s d'inactivité (au lieu de 90 s) ; agents `keepAlive` et `TCP_NODELAY` ajoutés au proxy vidéo/seek (`service/server/proxy.js`) ; interface `light` et `discoverMax = 80` par défaut. |
| **Moonlight** (`MoonLightS.MoonlightWasm`) | `on-boot="false"`, `auto-restart="false"` et `background-support="disable"` (0 Mo RAM au démarrage et une fois fermé). |
| **TV Installer** (`TboxInst01.Installer`) | `on-boot="false"`, `auto-restart="false"` et `background-support="disable"`. |
| **Twellie** (`Twellie001.Twellie`) | Correction du double chargement de `channel-page-scene.js` dans `index.html` ; 10 langues inutiles retirées (`en` + `fr` gardées) ; français et `pageSize = 20` par défaut ; tampons AVPlay réduits (1 s / 2 s) pour démarrer les directs plus vite ; transitions et `box-shadow` retirées directement dans `ui/styles.css`. |

Les réglages côté télé qui soulagent tous les menus (coupure de **HbbTV** sur la TNT, DNS chirurgical sur les 11 domaines Samsung sans casser `france.tv`/`Orange TV`/`Netflix`, aperçus Netflix, etc.) sont listés dans [docs/reglages-tele.md](docs/reglages-tele.md).

## Construire et installer

Placer les paquets `.wgt` d'origine dans `sources/` (ou passer `--source`), puis lancer :

```sh
python3 tools/fabriquer.py --source sources --sortie construit --tv-ip 192.168.1.X
python3 tools/essais.py --dossier construit
./scripts/installer.sh --tv 192.168.1.X --dossier construit
```

Il faut Python 3, Node.js (`node --check` et tests), OpenSSL (pour le test TLS local) et un outil de signature/installation comme [AeroTizen](https://github.com/helalaou/AeroTizen). Après l'installation, un redémarrage complet de la télé (maintenir *Marche* jusqu'au logo Samsung) met les certificats hôtes en cache et active le proxy rapide au démarrage suivant.

## Essais

```sh
python3 tools/essais.py
```

Vérifie la syntaxe des scripts, lance le proxy `scripts/tizentube-proxy.js` sur un port local avec un certificat de test (coupure des hôtes pub en `0 ms`, MITM TLS et réponse `200 OK` sur `/__tt_userscript.js` depuis la RAM), et contrôle l'intégrité des `.wgt` présents dans `construit/`.

MIT pour ces scripts. Les applications d'origine (AeroTizen, TizenTube, StremCompat, Moonlight, Tizen Toolbox, Twellie) gardent leurs licences respectives et ne sont pas redistribuées dans ce dépôt.
