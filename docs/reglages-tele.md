# Réglages système sur Samsung Q72D / Tizen 9

Ces réglages agissent sur toute la télé (menus Samsung, TNT, Netflix, Orange TV, YouTube), sans toucher aux partitions système ni risquer de boucle de démarrage.

## 1. Couper HbbTV (gros gain RAM sur la TNT française)

Sur la TNT en France, HbbTV garde un navigateur Chromium caché en arrière-plan par-dessus chaque chaîne (`France 2`, `TF1`, `M6`, `Arte`…) pour les bandeaux « bouton rouge ».

- *Paramètres → Diffusion → Paramètres avancés → Paramètres HbbTV* : **Désactivé**.

La TNT et l'application `france.tv` continuent de marcher normalement.

## 2. Bloquer uniquement les domaines pub / télémétrie / OTA Samsung (DNS chirurgical)

Un DNS anti-pub générique (type AdGuard DNS) casse souvent la lecture vidéo sur `france.tv`, `TF1+` ou `Orange TV`. Un profil **NextDNS** (ou filtre de box) qui bloque uniquement ces domaines calme les démons Samsung (`adagent`, `ACR`, `OSB`, mises à jour forcées) sans casser les replays français ni Netflix :

```text
samsungads.com
config.samsungads.com
samsungacr.com
log-config.samsungacr.com
gpm.samsungqbe.com
osb-v2.samsungqbe.com
osb-apps.samsungqbe.com
osb-apps-v2.samsungqbe.com
osb-auth-eusvc-v2.samsungqbe.com
samsungcloudsolution.net
samsungotn.net
```

Ne pas bloquer `*.samsung.com` ni `samsungcloudsolution.com` en entier (requis par la connexion au compte et certaines applis).

## 3. Réglages dans la télé

- **Écran de démarrage :** *Général et confidentialité → Options d'écran de démarrage* → couper *Démarrer avec Smart Hub* et *Lancement auto dernière appli*.
- **Confidentialité / ACR :** *Général et confidentialité → Conditions et confidentialité* → couper *Services d'informations de visionnage* et *Publicités ciblées*.
- **Mises à jour :** *Assistance → Mise à jour du logiciel* → couper *Mise à jour automatique*.
- **Énergie :** *Général et confidentialité → Économie d'énergie* → couper *Optimisation de la luminosité* et *Économie d'énergie automatique*.
- **Menu rapide (bouton Engrenage) :** tout à droite → *Modifier* → retirer les raccourcis inutilisés.
- **Samsung TV Plus :** vider les chaînes ou désactiver l'appli depuis le ruban Samsung pour couper son rafraîchissement EPG en fond.
- **Maintenance ponctuelle :** *Assistance → Maintenance de l'appareil → Gérer le stockage* → vider le cache des grosses applis (`Orange TV`, `Netflix`, `france.tv`, `Samsung Internet`), puis redémarrage complet (maintenir *Marche* jusqu'au logo Samsung).

## 4. Dans les applis du quotidien

- **Netflix** (depuis un PC ou téléphone → *Compte → Profil → Paramètres de lecture*) : désactiver *Lecture automatique des aperçus pendant la navigation*.
- **Samsung Internet** : activer un bloqueur de contenu natif dans les extensions du navigateur.
