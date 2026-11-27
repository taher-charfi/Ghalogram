# Ghalogram Terrain — application opérateur (Flutter)

L'application que l'opérateur Ghalogram utilise sur le terrain, connectée à la canne par Bluetooth.

**Parcours :** connexion → accueil (visites du jour et état de la canne) → association de la canne → préparation (carte du verger, parcours tiré au hasard, contrôles avant départ : canne, batterie, GPS, accord du propriétaire) → marche guidée (bande d'état canne/batterie/GPS/temps, progression par tronçon, arbres comptés sur la carte, aperçu de la récolte) → balayages demandés par la canne (partie à balayer, couverture, fruits trouvés, radar, tirage) → envoi au serveur → rapport scellé avec son code de vérification et son lien de partage.

La version qui rejouait une session simulée est conservée sur la branche git `simulation-prototype`.

## Lancer

1. Le serveur (voir `../backend`) :
   ```bash
   cd ../backend && .venv/Scripts/alembic upgrade head && .venv/Scripts/python -m app.cli seed-demo
   .venv/Scripts/python -m uvicorn app.main:app --port 8000
   ```
2. L'application, sur un téléphone Android ou iOS (le Bluetooth n'existe pas dans la version web) :
   ```bash
   flutter run -d <téléphone>
   ```
   Compte de démo : `amine@ghalogram.tn`, mot de passe affiché par `seed-demo`. Sur le téléphone, l'adresse du serveur
   (Réglages, en haut à droite) doit être celle de l'ordinateur sur le réseau local, pas `localhost`.

La cible web (`flutter run -d chrome`) reste utile pour travailler sur les écrans hors terrain : la canne y apparaît comme indisponible.

## La canne

| Fichier | Rôle |
|---|---|
| `lib/wand/wand_link.dart` | Interface commune (messages, état de la liaison, trous de séquence, dernier `status`, signal) |
| `lib/wand/ble_wand.dart` | `BleWand` (liaison réelle) et `WandScanner` (recherche des cannes), avec `flutter_reactive_ble` (licence BSD) |
| `lib/wand/ble_protocol.dart` | UUID du service GATT et découpage NDJSON des messages (contrat §1.1) |

Reconnexion automatique si la liaison coupe ; un trou dans les numéros `seq` déclenche un `resend_request`. La canne associée est mémorisée.

## Photo par arbre (sans canne)

Choisir le mode dans l'onglet **Canne** : **Photo par arbre** (par défaut) ou **Canne Bluetooth**.

- Pendant la marche, l'opérateur photographie chaque arbre du parcours avec la caméra du téléphone (ou la webcam de l'ordinateur dans le navigateur ; sans caméra : **Importer une photo**).
- Le serveur analyse chaque photo et renvoie les fruits comptés avec la photo annotée ; quand le tirage choisit un arbre, l'application demande une photo de près de la partie tirée.
- `lib/wand/camera_wand.dart` transforme chaque photo analysée en messages du contrat (§9) : le paquet, l'estimation et le rapport scellé sont les mêmes qu'avec la canne. Les photos apparaissent dans le rapport du client.
- Le modèle de détection n'est pas encore livré : le serveur utilise un analyseur de démonstration (chiffres aléatoires mais plausibles).

Test de bout en bout contre un serveur lancé : `flutter test test/photo_e2e_test.dart --dart-define=GHALO_SERVER=http://localhost:8000`

## Session

- `lib/session/route_planner.dart` tire le parcours : au moins deux tronçons par zone, sur des allées qui ne partagent aucun rang, départ aléatoire ; la graine est enregistrée dans le paquet pour que le tirage soit vérifiable.
- `lib/field/gps.dart` envoie un `gps_fix` par seconde à la canne pendant la marche.
- `lib/session/recorder.dart` enregistre tous les messages dans les deux sens et assemble le paquet de session du contrat (§6). Le serveur refait tout le calcul : le chiffre affiché pendant la marche n'est qu'un aperçu.

## Design

Construit autour du logo : **vert d'abord** (forêt profonde → vert → citron vert), **orange ensuite** pour ce qui demande l'attention de l'opérateur (parcours tiré, partie à balayer, fourchette à 90 %, action principale). Fond vert pâle, cartes blanches arrondies aux ombres douces, en-têtes en dégradé vert avec motif de verger vu du ciel et panneaux en verre, boutons en pilule, police Poppins, animations d'entrée et compteurs animés. Navigation flottante (Visites · Canne · Profil), curseur « Glisser pour démarrer » pour ne jamais lancer une mesure par erreur, vue de balayage orange plein écran avec anneau de couverture.

Tokens dans `lib/theme.dart` (mêmes valeurs que `../web/styles.css`), composants dans `lib/widgets/ui.dart`, logo dans `assets/brand/`. La police Poppins est incluse dans l'application (`assets/fonts`, licence OFL) : rien n'est téléchargé sur le terrain.

## Tests

```bash
flutter analyze
flutter test test/protocol_test.dart                         # découpage BLE, tirage du parcours
flutter test test/screens_test.dart --update-goldens         # rend chaque écran dans build/screens/
```

`test/screens_test.dart` rejoue une session du simulateur (`test/fixtures/session_32.json`) avec une fausse canne, propre aux tests, pour rendre la marche, le balayage et le rapport sans matériel.

## À faire

- Récupérer les nuages de points 3D après la marche (Wi-Fi Direct / USB, contrat §1).
- Envoi hors ligne : garder les sessions sur le téléphone et les envoyer au retour du réseau.
- Arabe (droite à gauche) en plus du français.
