# Demande client et identification du verger

**Ghalogram · Team Orbis · TSYP 14 / AOTN** — module ajouté le 20 novembre 2026

Ce module couvre tout ce qui se passe **avant** la mesure : l'agriculteur demande une visite sur le web, l'équipe la planifie, puis l'opérateur vérifie sur place, avec l'agriculteur, les limites du verger et la grille des arbres. Le parcours de mesure existant démarre ensuite sur ce plan vérifié, sans autre changement.

| | |
|---|---|
| **Pour l'agriculteur** | une page `/demande` en 5 étapes, sans compte ni mot de passe, en français ou en arabe ; un lien privé `/suivi/…` pour suivre, déplacer ou annuler |
| **Pour le propriétaire absent** | un lien `/accord/…` reçu par SMS pour donner ou refuser son accord |
| **Pour l'équipe** | trois sections dans le back-office : *Demandes*, *Tournées*, *Messages à envoyer* |
| **Pour l'opérateur** | un écran *Vérifier le verger* dans l'app (contour → rangs → arbres manquants) |
| **Côté serveur** | `app/booking/` (prix, créneaux, téléphone, messages, cycle de vie) et `app/geo/` (contour, grille, détection des rangs) |

---

## Sommaire

1. [Le parcours en une image](#1-le-parcours-en-une-image)
2. [Les écrans](#2-les-écrans)
3. [Cycle de vie d'une demande](#3-cycle-de-vie-dune-demande)
4. [Répartition des données](#4-répartition-des-données)
5. [Géométrie du verger : contour, grille, rangs](#5-géométrie-du-verger--contour-grille-rangs)
6. [Dans l'application de l'opérateur](#6-dans-lapplication-de-lopérateur)
7. [Règles métier : prix, jours, messages, téléphone](#7-règles-métier--prix-jours-messages-téléphone)
8. [API](#8-api)
9. [Où est le code](#9-où-est-le-code)
10. [Tester en local](#10-tester-en-local)
11. [Configuration](#11-configuration)
12. [Limites et suite](#12-limites-et-suite)

---

## 1. Le parcours en une image

```mermaid
flowchart LR
  subgraph A["① Agriculteur — web /demande"]
    direction TB
    A1["Place le verger<br/>sur la carte satellite"] --> A2["Trace les limites<br/>(facultatif)"]
    A2 --> A3["Variété, nombre d'arbres,<br/>accès"] --> A4["Besoin et<br/>date limite"]
    A4 --> A5["Voit le prix estimé<br/>et choisit un jour"] --> A6["Vérifie son téléphone<br/>(code à 6 chiffres)"]
    A6 --> A7["Donne son accord<br/>et envoie"]
  end
  subgraph B["② Équipe — back-office /bo"]
    direction TB
    B1["Demande reçue<br/>« À planifier »"] --> B2["Choisit le jour<br/>et l'opérateur"]
    B2 --> B3["Envoie le SMS<br/>de confirmation"]
  end
  subgraph C["③ Opérateur — app, dans le verger"]
    direction TB
    C1["L'agriculteur montre<br/>les limites"] --> C2["Corrige le contour<br/>(image + GPS)"]
    C2 --> C3["Règle sens et écarts<br/>des rangs"] --> C4["Marque les places<br/>vides"]
    C4 --> C5["Enregistre le plan<br/>→ parcours tiré au hasard"] --> C6["Mesure<br/>(flux existant)"]
  end
  A7 --> B1
  B3 --> C1
  C6 --> R["Rapport scellé<br/>lien envoyé au client"]
```

Le principe : **l'agriculteur déclare, l'opérateur vérifie.** Ce que le client trace sur internet sert à estimer le prix et à préparer la visite ; ce qui sert à mesurer, c'est le plan vérifié sur place.

```mermaid
sequenceDiagram
  autonumber
  actor F as Agriculteur
  participant W as Page /demande
  participant S as Serveur
  actor T as Équipe (back-office)
  actor O as Opérateur (app)
  F->>W: verger, contour, variété, besoin
  W->>S: POST /public/requests/quote
  S-->>W: surface, prix, durée, jours (tournées d'abord)
  F->>W: jour + téléphone
  W->>S: POST /phone/start → code ; POST /phone/verify → preuve
  W->>S: POST /public/requests (avec la preuve et l'accord)
  S-->>F: référence GH-D-XXXX + lien /suivi (SMS « reçue »)
  T->>S: POST /admin/requests/{id}/schedule (jour, opérateur)
  S-->>F: SMS « rendez-vous confirmé » (via la file Messages)
  O->>S: GET /operator/visits (visite + contact + accès)
  O->>S: POST /operator/orchards/{code}/row-hint
  S-->>O: sens et écarts lus sur l'image satellite
  loop à chaque réglage
    O->>S: POST …/layout/preview
    S-->>O: grille d'arbres (points numérotés)
  end
  O->>S: PUT …/layout (contour + grille vérifiés, révision n)
  O->>S: POST /sessions (mesure, inchangé)
  S-->>F: SMS « rapport prêt » + demande terminée
```

---

## 2. Les écrans

### 2.1 Page de demande `/demande` (agriculteur)

Cinq étapes, une seule question principale par étape. Le brouillon reste sur le téléphone de l'agriculteur (rien n'est envoyé avant la fin).

| ① Verger | ③ Rendez-vous |
|---|---|
| ![Étape verger](img/1-verger.jpg) | ![Étape rendez-vous](img/3-rendez-vous.jpg) |
| Carte satellite (Esri World Imagery). Un toucher place le verger ; en mode *Tracer les limites*, chaque toucher ajoute un coin, les coins se déplacent au doigt. La surface s'affiche en direct ; deux côtés qui se croisent sont signalés en rouge. | Le prix estimé est calculé sur la surface tracée (ou sur le nombre d'arbres). Les **jours de tournée** (un opérateur déjà dans le secteur) sont proposés d'abord, 15 DT moins cher. Un « ! » signale un jour après la date limite du client. |

| ② Besoin | ④ Vous | ⑤ Récapitulatif |
|---|---|---|
| ![Besoin](img/2-besoin.jpg) | ![Vous](img/4-vous.jpg) | ![Récapitulatif](img/5-recapitulatif.jpg) |
| Vendre sur pied, négocier, organiser la cueillette… et la date limite (ex. : rendez-vous avec l'acheteur). | Nom, téléphone vérifié par code, propriétaire ou non. Si le demandeur n'est pas le propriétaire, on demande le nom et le téléphone du propriétaire. | Chaque ligne a un bouton *Modifier* qui ramène à l'étape. |

| Demande envoyée | Suivi `/suivi/…` | Mobile, en arabe |
|---|---|---|
| ![Envoyée](img/6-envoyee.jpg) | ![Suivi](img/suivi.jpg) | ![Mobile arabe](img/mobile-ar.jpg) |
| Référence courte (lettres sans 0/O ni 1/I, lisible au téléphone) et lien de suivi personnel. | Avancement en 5 étapes, rendez-vous, prix, carte du verger, rapports quand ils sont prêts ; *Changer de jour* et *Annuler* tant que la visite n'a pas commencé. | Toute la page passe en arabe (droite à gauche) ; les SMS partent dans la langue choisie. |

### 2.2 Back-office `/bo` (équipe Ghalogram)

| Demandes | Détail d'une demande |
|---|---|
| ![Liste des demandes](img/bo-demandes.jpg) | ![Détail](img/bo-demande-detail.jpg) |
| Compteurs (à planifier, sans accord, planifiées, numéros à rappeler), filtres, tableau cliquable. | Infos client, accord (qui, quand, comment), carte avec le contour du client, **planification** (jours proposés, opérateur, moment), messages, refus motivé. Planifier crée une visite par verger. |

| Messages à envoyer | Tournées |
|---|---|
| ![Messages](img/bo-messages.jpg) | ![Tournées](img/bo-tournees.jpg) |
| Tant qu'aucune passerelle SMS n'est choisie : *Ouvrir WhatsApp* ouvre le message prêt, puis *Marquer envoyé*. | Un jour, un secteur, un rayon, un opérateur, une capacité. La barre montre le remplissage. |

La vue d'ensemble du back-office affiche aussi « *n* demande(s) à planifier » et « *n* message(s) à envoyer ».

### 2.3 Application de l'opérateur

Voir [§6](#6-dans-lapplication-de-lopérateur).

---

## 3. Cycle de vie d'une demande

```mermaid
stateDiagram-v2
  direction LR
  [*] --> awaiting_consent: envoyée par un non-propriétaire
  [*] --> submitted: envoyée par le propriétaire<br/>(accord coché)
  awaiting_consent --> submitted: le propriétaire accepte<br/>(lien SMS ou appel)
  awaiting_consent --> cancelled: le propriétaire refuse
  submitted --> scheduled: l'équipe planifie<br/>(jour + opérateur)
  scheduled --> submitted: le client change de jour
  scheduled --> done: tous les rapports scellés
  submitted --> cancelled: le client annule
  scheduled --> cancelled: le client annule<br/>(avant le début)
  awaiting_consent --> rejected: l'équipe refuse
  submitted --> rejected
  scheduled --> rejected
  done --> [*]
  cancelled --> [*]
  rejected --> [*]
```

| Statut | Affiché au client | Affiché à l'équipe | Qui le change |
|---|---|---|---|
| `awaiting_consent` | En attente de l'accord du propriétaire | Attend le propriétaire | propriétaire (lien `/accord`) ou équipe (appel) |
| `submitted` | Reçue, en cours de planification | **À planifier** | équipe |
| `scheduled` | Rendez-vous confirmé | Planifiée | équipe ; client (changer de jour) |
| `done` | Terminée | Terminée | automatique, au scellement du dernier rapport |
| `cancelled` | Annulée | Annulée | client ou propriétaire |
| `rejected` | Non retenue | Refusée | équipe (raison envoyée au client) |

Règles de sécurité :

- **Jamais de visite sans accord** : la planification est refusée (409) tant qu'aucun `Consent` n'existe ; la visite créée porte `owner_consent = true` et l'app refuse de démarrer sans lui (règle existante).
- Une demande **ne peut plus être annulée ni déplacée** dès qu'une de ses visites a commencé.
- Toutes les transitions passent par `app/booking/service.py` (les routeurs ne changent jamais un statut eux-mêmes).

---

## 4. Répartition des données

### 4.1 Schéma

```mermaid
erDiagram
  CUSTOMERS ||--o{ SERVICE_REQUESTS : "demande"
  SERVICE_REQUESTS ||--|{ REQUEST_ORCHARDS : "porte sur"
  ORCHARDS ||--o{ REQUEST_ORCHARDS : ""
  SERVICE_REQUESTS ||--o{ CONSENTS : "accord"
  SERVICE_REQUESTS ||--o{ VISITS : "devient"
  SERVICE_REQUESTS }o--o| TOURS : "jour de tournée"
  SERVICE_REQUESTS ||--o{ OUTBOX_MESSAGES : "SMS"
  ORCHARDS ||--o{ ORCHARD_LAYOUTS : "versions du plan"
  ORCHARDS ||--o{ VISITS : ""
  USERS ||--o{ TOURS : "opérateur"
  USERS ||--o{ ORCHARD_LAYOUTS : "vérifié par"

  SERVICE_REQUESTS {
    uuid id PK
    string ref "GH-D-7K3P"
    string track_token "lien /suivi"
    string status
    string purpose
    date deadline
    date wished_day
    string wished_period
    float price_estimate_dt
    string consent_token "lien /accord"
  }
  ORCHARDS {
    uuid id PK
    string code "ORC-0005"
    json polygon "contour actuel"
    json zones "existant"
    json tree_positions "existant"
    json declared "ce que dit le client"
    json layout "contour + réglages + comptes"
    string layout_status "none | declared | verified"
    int layout_revision
    text access_note
  }
  ORCHARD_LAYOUTS {
    uuid id PK
    int revision
    string status
    json document
  }
  CONSENTS {
    string given_by
    string method "web_form | owner_link | phone_call | on_site"
    datetime given_at
  }
  TOURS {
    date day
    string area
    float radius_km
    int capacity_visits
  }
  OUTBOX_MESSAGES {
    string to_phone
    string kind
    text body
    datetime sent_at
  }
  PHONE_CODES {
    string phone
    string code_hash "HMAC, jamais le code"
    string verified_token
  }
```

### 4.2 Qui écrit quoi

| Donnée | Écrite par | Lue par | Remarque |
|---|---|---|---|
| `orchards.declared` | client (`/demande`) | équipe, opérateur | nombre d'arbres, rangs, âge, maturité **tels que déclarés** ; jamais écrasé |
| `orchards.polygon` + `layout_status = declared` | client | équipe, opérateur | contour tracé sur internet, révision 1 |
| `orchards.layout`, `zones`, `tree_positions` + `verified` | **opérateur, sur place** | app (route), estimation, rapport | une nouvelle révision à chaque enregistrement |
| `orchard_layouts` | serveur, à chaque enregistrement | audit | historique complet : on sait sur quel plan chaque mesure a été faite |
| `orchards.trees_declared` | client, puis opérateur | estimation | après vérification : nombre **confirmé** avec l'agriculteur (sinon le compte de la grille) |
| `service_requests.*` | client, équipe | client (`/suivi`), équipe | prix estimé figé à l'envoi ; le prix de la visite est fixé à la planification |
| `consents` | client, propriétaire, équipe | équipe, app | une ligne par accord, avec la méthode et la version du texte |
| `visits.request_id`, `visits.period` | serveur (planification) | app | relie la visite à la demande ; l'app affiche le contact et l'accès |
| `outbox_messages` | serveur | équipe | file des SMS ; `sent_at` rempli à l'envoi |
| `phone_codes` | serveur | serveur | code haché (HMAC-SHA256), 10 min, 5 essais, 3 codes/heure |

### 4.3 Format du plan (`orchards.layout`)

```json
{
  "outline":  [{"lat": 36.637639, "lon": 10.608244}, "…"],
  "holes":    [],
  "rows":     {"bearing_deg": 57.7, "row_spacing_m": 10.9, "tree_spacing_m": 10.1,
               "offset_along_m": -1.69, "offset_across_m": 0.91, "margin_factor": 0.5},
  "removed":  ["R3-T7", "R12-T1"],
  "counts":   {"grid": 517, "formula": 566, "confirmed": 512},
  "area_ha":  6.26,
  "method":   "operator_on_site",
  "verified_at": "2026-11-24T09:12:00+00:00",
  "verified_by": "Amine"
}
```

`tree_positions` garde exactement le format déjà lu par l'app et le moteur d'estimation (`row`, `idx` en base 0, `lat`, `lon`, `zone`), avec en plus `id` = `R{rang}-T{arbre}` en base 1 pour les humains.

---

## 5. Géométrie du verger : contour, grille, rangs

Tout est calculé **côté serveur** (`app/geo/`), pour que l'app, les pages web et le rapport utilisent la même numérotation.

### 5.1 Plan local et contrôles (`plane.py`)

- Les points (lat, lon) sont projetés sur un **plan tangent local** en mètres (ellipsoïde WGS84). Sur quelques centaines de mètres, l'erreur sur la surface est < 0,01 % : pas besoin de bibliothèque de projection.
- Surface : formule du lacet (*shoelace*) ; trous (puits, bâtiments) soustraits.
- Contour **refusé, jamais réparé en silence** si : moins de 3 coins, plus de 300 points, deux côtés qui se croisent, surface < 0,02 ha ou > 200 ha, trou hors du verger. Le message d'erreur est en français, prêt à afficher.

### 5.2 Grille des arbres (`grid.py`)

```
            u (sens des rangs, cap = bearing)
            ▲
   R1  ●  ●  ●  ●  ●        un point tous les « tree_spacing » le long de u
   R2  ●  ●  ●  ●  ●        un rang tous les « row_spacing » le long de v
   R3  ●  ●  ●  ✕  ●        ✕ = place vide marquée par l'opérateur (R3-T4)
       └──────────▶ v (à droite de u)
```

1. Repère tourné : `u` le long des rangs (cap 0–180° depuis le nord), `v` en travers.
2. Points `origine + décalage + i·écart_arbres·u + j·écart_rangs·v` sur tout le rectangle englobant.
3. On garde les points **dans le contour, hors des trous, à au moins ½ écart du bord** (marge réglable).
4. Numérotation : rangs R1, R2… de gauche à droite en marchant le long de `u` ; arbres T1, T2… depuis le début du rang. Une place vide **garde son numéro** (l'arbre suivant reste T8), pour que la numérotation corresponde au terrain.
5. Zones : bandes de rangs contiguës (~12 rangs, 4 zones max, au moins 4 rangs par zone) : le planificateur de parcours tire 2 tronçons par zone.
6. Contrôles : nombre de la grille comparé à la surface ÷ (écart × écart) et au nombre déclaré ; écart > 15 % → avertissement à l'opérateur.

### 5.3 Sens et écarts lus sur l'image satellite (`rows.py`)

Des arbres plantés en grille donnent des **pics nets dans le spectre** (transformée de Fourier 2D) de l'image :

1. Image Esri au zoom 18 (~0,48 m/pixel), 512 × 512 px centrée sur le verger ; indice de végétation ExG = 2V − R − B ; **masque** : seuls les pixels dans le contour comptent.
2. FFT 2D avec fenêtre de Hann ; on cherche le pic le plus fort entre 3 m et 14 m de période (en dessous : texture des couronnes), puis le second pic à plus de 30° du premier.
3. La plus grande période = écart entre rangs ; le sens des rangs est perpendiculaire à son vecteur de fréquence. Confiance = hauteur du pic / bruit médian.
4. **Calage** : on essaie 12 × 12 décalages dans une maille et on garde celui qui met le plus de végétation sous les points.
5. Si l'image est illisible (confiance < 0,35, pas de réseau) : sens = grand côté du rectangle d'aire minimale du contour, écarts habituels 6 × 4 m. L'opérateur ajuste dans tous les cas.

Résultat réel sur le verger de démonstration (Béni Khalled) — sens 57,7°, écarts 10,9 × 10,1 m, calage automatique, contour tel que tracé par le client :

![Grille calculée par le serveur sur l'image satellite](img/grille-sur-image-satellite.jpg)

On voit aussi pourquoi la vérification sur place est utile : le coin droit du contour englobe la haie ; l'opérateur le déplace ou marque ces points comme vides.

---

## 6. Dans l'application de l'opérateur

### 6.1 Liste des visites et préparation

- Chaque visite affiche le moment (*Matin* / *Après-midi*) et, si besoin, **« Plan à vérifier »**.
- L'écran de préparation montre la **carte de contact** (nom, téléphone, propriétaire, indication d'accès, remarque du client, alerte si personne sur place) et un nouveau contrôle **« Plan du verger »** :

| État du plan | Contrôle | Démarrage |
|---|---|---|
| vérifié sur place | ✓ « Vérifié sur place · *n* arbres » | autorisé |
| tracé par le client / plan bureau | ⚠ « à vérifier » + bouton **Vérifier** | autorisé (plan existant) |
| aucune grille | ✕ « À tracer avec l'agriculteur » | **bloqué** tant que le plan n'est pas fait |

### 6.2 Écran « Vérifier le verger » (`lib/screens/layout_screen.dart`)

Carte satellite plein écran (`flutter_map`, mêmes images Esri) et un panneau en bas, en 3 étapes :

| Étape | Ce que fait l'opérateur | Ce que montre l'écran |
|---|---|---|
| **1 · Contour** | marche avec l'agriculteur jusqu'aux coins (*Coin à ma position*, GPS) ou touche les coins sur l'image ; toucher un coin le sélectionne, toucher la carte le déplace ; un nouveau coin s'insère sur le côté le plus proche | surface en direct, nombre de coins, surface déclarée, alerte « côtés croisés » |
| **2 · Rangs** | part de la proposition du serveur, ajuste le sens (curseur), les écarts (± 0,5 m) et les décalages jusqu'à ce que les points blancs tombent sur les troncs | grille redessinée ~0,35 s après chaque réglage, compte de la grille, rangs, nombre déclaré, avertissements |
| **3 · Arbres** | touche les places sans arbre (mort, arraché, puits) ; confirme le nombre avec l'agriculteur | places vides en rouge, compte final, champ « nombre confirmé » |

*Enregistrer le plan* envoie le tout au serveur, qui crée une nouvelle révision et renvoie le plan : l'écran de préparation **retire au hasard un nouveau parcours** sur cette grille.

### 6.3 Planificateur de parcours (`lib/session/route_planner.dart`)

Un seul changement : la longueur d'un tronçon est calculée sur **les deux rangs de son allée**, et non plus sur le rang le plus court du verger. Sur un verger régulier le résultat est identique (même tirage pour la même graine) ; sur un verger irrégulier (contour réel), les tronçons ne sont plus raccourcis par un petit rang de bord.

---

## 7. Règles métier : prix, jours, messages, téléphone

### 7.1 Prix et durée (`app/booking/pricing.py`) — *tarif illustratif*

| Règle | Valeur |
|---|---|
| Premier hectare | 60 DT |
| Chaque hectare commencé en plus | + 15 DT |
| Jour de tournée | − 15 DT (jamais moins de 45 DT) |
| Surface inconnue (pas de contour) | nombre d'arbres ÷ 300 arbres/ha |
| Durée sur place | 30 min + 25 min/ha (minimum 0,5 ha) |

Le prix affiché au client est une **estimation** ; l'équipe peut fixer un autre prix par verger à la planification.

### 7.2 Jours proposés (`app/booking/slots.py`)

1. **Tournées** dont le centre est à moins de `radius_km` du verger et qui ont encore de la place → en premier.
2. Puis les jours ouvrés (pas le dimanche) de J+2 à J+28 où les opérateurs ont de la place (`opérateurs actifs × 4 visites/jour`), 10 au maximum.
3. Un jour après la date limite du client reste proposé mais signalé.

### 7.3 Messages (`app/booking/messages.py`)

| Événement | Destinataire | Type |
|---|---|---|
| Demande envoyée | client | `received` (avec lien de suivi) |
| Demandeur ≠ propriétaire | propriétaire | `consent_needed` (avec lien `/accord`) |
| Propriétaire d'accord | client | `consent_given` |
| Planification | client | `scheduled` (jour, moment, prénom de l'opérateur, prix) |
| Annulation / refus | client | `cancelled` / `rejected` (avec la raison) |
| Rapport scellé | client | `report_ready` (lien du rapport) |

Textes en français et en arabe (selon la langue de la page). Ils vont dans `outbox_messages` ; une passerelle SMS/WhatsApp se branchera à cet endroit.

### 7.4 Téléphone (`app/booking/phone.py`)

- Numéros normalisés : `22 123 456`, `0021622123456`, `+216 22 123 456` → `+21622123456`.
- `PHONE_VERIFICATION=dev` : le code s'affiche sur la page (démonstration ; **désactivé automatiquement en production**). `off` : pas de code, la demande est marquée « Numéro non vérifié : rappeler avant de planifier ».
- La preuve de vérification ne sert qu'une fois.

---

## 8. API

### 8.1 Public (sans connexion) — `routers/requests_public.py`

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/public/requests/config` | variétés, mode de vérification, imagerie, centre de la carte |
| POST | `/public/requests/phone/start` | envoie un code (renvoie `dev_code` en mode dev) |
| POST | `/public/requests/phone/verify` | vérifie le code → `phone_proof` |
| POST | `/public/requests/quote` | surface, prix normal / tournée, durée, jours proposés |
| POST | `/public/requests` | crée la demande → `ref`, `status`, `track_url` |
| GET | `/public/requests/track/{token}` | ce que voit le client sur `/suivi` |
| GET | `/public/requests/track/{token}/days` | jours pour changer de rendez-vous |
| POST | `/public/requests/track/{token}/move` | nouveau jour souhaité |
| POST | `/public/requests/track/{token}/cancel` | annulation |
| GET / POST | `/public/requests/consent/{token}` | page et réponse du propriétaire |

### 8.2 Back-office (admin) — `routers/requests_admin.py`

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/admin/requests[?status=]` | liste |
| GET | `/admin/requests/{id}` | détail, accords, vergers, visites, jours proposés |
| POST | `/admin/requests` | demande prise au téléphone (sans code) |
| POST | `/admin/requests/{id}/schedule` | jour + opérateur (+ moment, prix) → visites |
| POST | `/admin/requests/{id}/consent` | accord donné au téléphone ou sur place |
| POST | `/admin/requests/{id}/reject` | refus motivé |
| GET / POST / DELETE | `/admin/tours` | tournées |
| GET | `/admin/messages[?pending=]` | file des messages (+ lien WhatsApp) |
| POST | `/admin/messages/{id}/sent` | marquer envoyé |

### 8.3 Opérateur — ajouts dans `routers/field.py`

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/operator/visits` | **+ `contact`, `period`, `request_id`** |
| GET | `/operator/orchards/{code}/plan` | **+ `layout`, `layout_status`, `layout_revision`, `declared`, `access_note`** |
| POST | `/operator/orchards/{code}/row-hint` | sens, écarts et décalages proposés |
| POST | `/operator/orchards/{code}/layout/preview` | grille pour ces réglages (non enregistrée) |
| PUT | `/operator/orchards/{code}/layout` | enregistre contour + grille (nouvelle révision) → plan |

Seul un opérateur **assigné à une visite du verger** peut lire ou modifier son plan (404 sinon).

---

## 9. Où est le code

```
software/
├── backend/app/
│   ├── booking/                    ← demandes clients
│   │   ├── pricing.py              prix et durée
│   │   ├── slots.py                jours proposés, tournées proches
│   │   ├── phone.py                normalisation, codes à usage unique
│   │   ├── messages.py             textes FR/AR, file outbox
│   │   └── service.py              cycle de vie (créer, accord, planifier, annuler, terminer)
│   ├── geo/                        ← géométrie du verger
│   │   ├── plane.py                plan local, surface, contrôles du contour
│   │   ├── grid.py                 grille, numérotation, zones, document du plan
│   │   ├── rows.py                 FFT sur l'image satellite, calage
│   │   └── layout.py               aperçu, enregistrement (révisions), proposition de rangs
│   ├── routers/requests_public.py  API publique
│   ├── routers/requests_admin.py   API back-office
│   ├── routers/field.py            + 3 routes de plan pour l'opérateur
│   ├── models.py                   + 7 tables, + colonnes orchards / customers / visits
│   └── schemas.py                  + formats d'entrée/sortie (section « grower requests »)
├── backend/migrations/versions/448d757a5965_grower_requests_and_orchard_layout.py
├── backend/tests/test_geo.py       10 tests géométrie
├── backend/tests/test_requests.py   8 tests du parcours complet
├── web/
│   ├── demande/
│   │   ├── demande.js              formulaire en 5 étapes
│   │   ├── suivi.js                pages /suivi et /accord
│   │   ├── map.js                  carte satellite, outil de tracé, surface
│   │   ├── strings.js              textes FR/AR
│   │   └── demande.css             styles (mêmes couleurs que le reste)
│   └── bo-requests.js              back-office : Demandes, Tournées, Messages
└── field_app/lib/
    ├── screens/layout_screen.dart  « Vérifier le verger »
    ├── screens/prepare_screen.dart + carte contact, contrôle du plan
    ├── screens/visits_screen.dart  + moment, « Plan à vérifier »
    ├── session/route_planner.dart  tronçons calculés par allée
    └── api.dart                    + Contact, GridPreview, rowHint / previewLayout / saveLayout
```

---

## 10. Tester en local

```bash
cd software/backend
.venv/Scripts/python -m pip install -e ".[dev]"      # numpy est ajouté aux dépendances
.venv/Scripts/alembic upgrade head                    # applique la migration 448d757a5965
.venv/Scripts/python -m app.cli seed-demo             # + 2 tournées et 2 demandes de démonstration
.venv/Scripts/python -m uvicorn app.main:app --port 8000
.venv/Scripts/python -m pytest                        # 37 tests
```

Scénario de démonstration (5 minutes) :

1. http://localhost:8000/demande — placez un verger, tracez 4 coins, continuez jusqu'au code (affiché à l'écran en mode dev), envoyez. Notez la référence.
2. Ouvrez le lien de suivi : étapes 1 et 2 cochées.
3. http://localhost:8000/bo/demandes (`admin@ghalogram.tn`) — ouvrez la demande, choisissez un jour et *Amine (operator)*, *Planifier*. Allez dans *Messages à envoyer* : le SMS de confirmation est prêt.
4. Rechargez le suivi : « Rendez-vous confirmé ».
5. App terrain (`amine@ghalogram.tn`) : la visite apparaît avec « Plan à vérifier » ; *Vérifier* → contour → rangs → arbres → *Enregistrer le plan* ; le parcours se redessine.

Application Flutter : après mise à jour, lancer `flutter pub get` (nouvelles dépendances `flutter_map` et `latlong2`) puis `flutter analyze`.

---

## 11. Configuration

Nouvelles variables (`.env`, toutes facultatives) :

| Variable | Défaut | Rôle |
|---|---|---|
| `PHONE_VERIFICATION` | `dev` | `dev` : code affiché (jamais en production) · `off` : pas de code, rappel par l'équipe |
| `BOOKING_LEAD_DAYS` | `2` | premier jour proposé après aujourd'hui |
| `BOOKING_HORIZON_DAYS` | `28` | dernier jour proposé |
| `VISITS_PER_OPERATOR_DAY` | `4` | capacité d'un opérateur par jour |
| `IMAGERY_TILE_URL` | Esri World Imagery | tuiles lues par le serveur pour détecter les rangs ; vide = pas de détection |
| `PUBLIC_VERIFY_URL` | `http://localhost:8000` | base des liens envoyés par SMS (`/suivi`, `/accord`, `/r`) |

---

## 12. Limites et suite

| Sujet | Aujourd'hui | Suite |
|---|---|---|
| SMS | file de messages, envoi manuel via WhatsApp | brancher une passerelle (opérateur tunisien ou WhatsApp Business) dans `phone.deliver_code` et la file |
| Imagerie | Esri World Imagery (usage à valider pour un service commercial) | contrat d'imagerie ou orthophotos ; date de prise de vue affichée |
| Détection des rangs | FFT + calage, bon sur les plantations régulières | vergers mélangés ou très jeunes : détection d'arbres individuels (modèle de l'équipe IA) |
| Contour | un bloc par verger, trous gérés par l'API mais pas encore dessinables dans l'app | dessin des zones exclues ; plusieurs blocs |
| Tarif | illustratif | grille tarifaire réelle, paiement mobile |
| Hors ligne | l'écran *Vérifier le verger* a besoin du réseau (aperçu calculé par le serveur) | calcul de la grille dans l'app + tuiles en cache (attention aux licences : éviter les paquets GPL) |
| Compte client | lien privé par demande, pas d'historique global | espace client par numéro de téléphone (code SMS) |
