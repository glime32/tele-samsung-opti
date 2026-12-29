# tele-samsung-opti

Scripts Python et Node pour alléger les paquets `.wgt` installés sur une télé Samsung sous Tizen 9 (testé sur une QLED Q72D 2024 à 1 832 Mo de RAM) : moins de RAM en fond, lancements d'applis plus directs, moins de travail inutile sur le CPU ARMv7 et 5,1 Mo retirés sur les paquets. [English version](README.en.md)

`tools/fabriquer.py` lit les paquets `.wgt` d'origine, modifie les fichiers directement à la source (pas de feuille CSS empilée par-dessus), retire les commentaires JS/CSS et ressources mortes, vérifie chaque fichier JS (`node --check`) et XML, puis écrit les paquets optimisés. Si une version en amont change une ancre attendue, le script s'arrête au lieu de deviner.

## Ce qui est modifié dans chaque paquet

| Paquet | Taille `.wgt` | Modifications appliquées |
| --- | --- | --- |
| **AeroTizen** (`DclHome001.Home`) | `3,50 Mo → 269 Ko` | Backport des correctifs amont `#481` (cache `getAppMetaData`, `1 111 ms → 3 ms`), `#550` (abonnement ciblé du slider Réglages, `68 ms → 6 ms`) et `#554` (`transform` direct sur `.rows`, `42 ms → 23 ms`) ; cache RAM 60 s du mode *Native Home* dans `prepareAppLaunch()` (zéro lecture flash avant lancement d'appli) ; suppression de l'appel HTTP `/home` au retour en mode natif ; 11 langues retirées (`-204 Ko` dans `launcher-ui.js`) ; `launcher-diagnostics.js` remplacé par un stub de 350 o (zéro IndexedDB / XHR / flash) ; ombres floues, transitions et `will-change` retirés directement dans `theme-classic.css` et `launcher-ui.css` ; `contain: layout style` sur les tuiles ; chargement à la demande des 7 autres thèmes ; polices non latines (`606 Ko`) et photos météo (`2,4 Mo`) retirées ; sondage HDMI passé de 5 s à 60 s ; commentaires retirés dans `service/*.js`. |
| **TizenTube** (`xvvl3S1TT1.TizenTubeStandalone`) | `1,17 Mo → 1,01 Mo` | Proxy pur Node de 8 Ko (`scripts/tizentube-proxy.js`) : une fois les 2 certificats hôtes en cache sur disque, ne charge plus `3,7 Mo` d'Express, `node-forge`, `adbhost`, `chrome-remote-interface` ni le port `8100` (`legacy.js` en secours au 1er démarrage, allégé de `1,00 Mo` de commentaires) ; `SecureContext` OpenSSL précompilé et un seul `tls.Server`/`http.Server` réutilisé ; `https.Agent` en `keepAlive` + `TCP_NODELAY` ; coupure en `0 ms` des hôtes publicitaires au proxy (sans toucher à `s.youtube.com`) ; fichiers de dev inutilisés (`package-lock.json`, `service/utils/*`) retirés ; `userScript.js` allégé de 30 langues (`662 Ko → 408 Ko`) et servi depuis la RAM (`/__tt_userscript.js`) ; animations de listes/scroll coupées dans `window.tectonicConfig` ; `console.log`/`console.info` retirés des boucles chaudes ; backports amont `#808` (proxy réservé à la télé), `#816` (touches Volume en mode écran éteint) et `#818` (`MediaSource.isTypeSupported` 4K 60fps) ; filtrage des bannières promo d'accueil (`header`, `tvMastheadRenderer`, `carouselHeaderRenderer`, `bannerPromoRenderer`, suites au scroll) ; aperçus auto, DeArrow et vérif MàJ désactivés par défaut. |
| **Tizen Homebrew** (`GJBBYNLkgP.TizenHomebrew`) | `1,92 Mo → 396 Ko` | Musique de fond non compressée `ui/dist/theme.wav` (`1,62 Mo`) retirée et `AudioContext` neutralisé ; `on-boot="false"`, `auto-restart="false"` et `background-support="disable"`. |
| **StremCompat** (`StrmCompat.App`) | `1,49 Mo → 1,35 Mo` | `background-support="disable"` (0 Mo RAM à la fermeture) ; arrêt du serveur Node après 30 s d'inactivité (au lieu de 90 s) ; agents `keepAlive` et `TCP_NODELAY` ajoutés au proxy vidéo/seek (`service/server/proxy.js`) ; 8 langues serveur inutiles retirées (`fr.json` gardé) ; `-96 Ko` de commentaires dans `service/*.js` ; interface `light` et `discoverMax = 80` par défaut. |
| **Twellie** (`Twellie001.Twellie`) | `147 Ko → 106 Ko` | Correction du double chargement de `channel-page-scene.js` dans `index.html` ; 10 langues et 8 favicons web inutiles retirés ; `-53 Ko` de commentaires JS ; français et `pageSize = 20` par défaut ; tampons AVPlay réduits (1 s / 2 s) ; transitions et `box-shadow` retirées directement dans `ui/styles.css`. |
| **Moonlight** (`MoonLightS.MoonlightWasm`) | `2,45 Mo` | `on-boot="false"`, `auto-restart="false"` et `background-support="disable"` (0 Mo RAM au démarrage et une fois fermé). |
| **TV Installer** (`TboxInst01.Installer`) | `190 Ko` | `on-boot="false"`, `auto-restart="false"` et `background-support="disable"`. |

Les réglages côté télé qui soulagent tous les menus (coupure de **HbbTV** sur la TNT, DNS chirurgical sur les 11 domaines Samsung sans casser `france.tv`/`Orange TV`/`Netflix`, aperçus Netflix, etc.) sont listés dans [docs/reglages-tele.md](docs/reglages-tele.md).

## Construire et installer

**Télécharger :** [dernière version](https://github.com/glime32/tele-samsung-opti/releases/latest), prêt à servir.

Placer les paquets `.wgt` d'origine dans `sources/` (ou passer `--source`), puis lancer :

```sh
python3 tools/fabriquer.py --source sources --sortie construit --tv-ip 192.168.1.X
python3 tools/essais.py --dossier construit
./scripts/installer.sh --tv 192.168.1.X --dossier construit
```

Il faut Python 3, Node.js, OpenSSL (pour le test TLS local) et un outil de signature/installation comme [AeroTizen](https://github.com/helalaou/AeroTizen). Après l'installation, un redémarrage complet de la télé (maintenir *Marche* jusqu'au logo Samsung) met les certificats hôtes en cache et active le proxy rapide au démarrage suivant.

## Essais

```sh
python3 tools/essais.py
```

Vérifie la syntaxe des scripts, lance `scripts/tizentube-proxy.js` sur un port local avec un certificat de test (coupure des hôtes pub en `0 ms`, MITM TLS et réponse `200 OK` sur `/__tt_userscript.js` depuis la RAM), et passe `node --check` sur chaque fichier JS de chaque `.wgt` présent dans `construit/`.

MIT pour ces scripts. Les applications d'origine (AeroTizen, TizenTube, Tizen Homebrew, StremCompat, Moonlight, Tizen Toolbox, Twellie) gardent leurs licences respectives et ne sont pas redistribuées dans ce dépôt.
