# Codes USSD de Madagascar

Les codes USSD de **Yas** (ex-Telma) et **MVola**, d'**Orange** et **Orange
Money**, et d'**Airtel** et **Airtel Money**, rassemblés dans
[`codes.json`](codes.json). Ils viennent des sites des opérateurs et du web.
Chaque jour, des robots relisent les sites officiels et mettent le catalogue à
jour tout seuls : forfaits nouveaux, prix changés, offres retirées, codes disparus.

Le catalogue est fait pour l'application [TeleCard](https://github.com/elsycharles/telecard-android).
Elle l'intègre, puis télécharge la version publiée une fois par jour et à la
demande. Il est libre pour tout autre usage :

```
https://raw.githubusercontent.com/elsycharles/telecard-ussd-codes/main/codes.json
```

On y trouve des codes simples (`#359#`), des menus (`#144#`), des codes
enchaînés (`#144#3*1*3#`, `#111*1*4*1#`) et des codes à remplir, avec un code
secret ou un montant (`#311*{montant}*{numero}*{pin}#`). On y trouve aussi les
numéros courts qu'Orange fait composer comme un appel (`109*2*1000`).

## D'où vient chaque code

Chaque code cite ses sources (lien et date de lecture) et porte un statut :

| `status` | Signifie |
|---|---|
| `official` | Une page ou une publication de l'opérateur lui-même le donne. |
| `tested` | Quelqu'un l'a composé sur son téléphone et l'a vu marcher (date, sans lien). |
| `unverified` | Seuls d'autres sites le donnent. À essayer avec prudence. |

| Opérateur | Sources officielles | Mis à jour |
|---|---|---|
| Yas | forfaits de yas.mg et de services.yas.mg | **chaque jour, par un robot** ([`ussd_codes/yas.py`](ussd_codes/yas.py)) |
| Yas / MVola | autres pages de yas.mg, services.yas.mg, mvola.mg | à la main, revérifiés chaque jour |
| Orange | pages des forfaits de orange.mg | **chaque jour, par un robot** ([`ussd_codes/orange.py`](ussd_codes/orange.py)) |
| Orange / Orange Money | « Codes utiles » de orange.mg | **chaque jour, par un robot** ; nommés à la main |
| Airtel / Airtel Money | conditions générales d'Airtel Money, pages Facebook et X d'Airtel | **à la main** : le site airtel.mg ne se lit pas automatiquement |

Airtel publie très peu de codes. La plupart des siens sont donc `unverified` :
les vôtres sont les bienvenus (voir plus bas).

## Les règles de sécurité

La validation (`ussd_codes/model.py`) refuse de publier un code qui les enfreint :

- **Jamais de code secret dans un code.** Il est toujours un champ `{pin}`, de
  type `pin`, que l'application masque et ne garde pas.
- **Jamais de numéro de téléphone** ni de compte : neuf chiffres d'affilée sont
  refusés. Un numéro est toujours un champ `{numero}`.
- **Tout ce qui fait quelque chose se confirme.** Acheter, envoyer, retirer,
  payer, changer un réglage : `kind` vaut `action` et `confirm` vaut `true`.
  Un transfert, un retrait, un paiement ou un forfait est toujours une `action`.
- **Un code non vérifié ne dépense jamais d'argent tout seul.** Il peut
  consulter ou ouvrir un menu, mais pas acheter un forfait ni envoyer un montant.
  Pour ça, il faut une source officielle ou un test.
- **Une source « officielle » est sur un site de l'opérateur.** La liste de ses
  sites est dans `sources/<opérateur>.json`.

## Format (schema 1)

```json
{
  "schema": 1,
  "updatedAt": "2026-12-02",
  "checkedAt": "2026-12-02",
  "country": "MG",
  "license": "CC-BY-SA-4.0",
  "attribution": "TeleCard USSD codes, https://github.com/elsycharles/telecard-ussd-codes",
  "categories": [{ "id": "balance", "title": { "fr": "Solde et suivi", "mg": "…", "en": "…" } }],
  "operators": [
    { "id": "yas", "name": "Yas", "money": "MVola", "formerNames": ["Telma"],
      "mccMnc": ["64604"], "prefixes": ["034", "038"] }
  ],
  "codes": [
    {
      "id": "yas-transfert-credit",
      "operator": "yas",
      "category": "recharge",
      "title": { "fr": "Envoyer du crédit", "mg": "Mandefa fahana", "en": "Send airtime" },
      "code": "#311*{montant}*{numero}*{pin}#",
      "dial": "ussd",
      "kind": "action",
      "confirm": true,
      "fields": [
        { "name": "montant", "type": "amount", "label": { "fr": "Montant", "mg": "Vola", "en": "Amount" } },
        { "name": "numero", "type": "phone", "label": { "fr": "Numéro", "mg": "Laharana", "en": "Phone number" } },
        { "name": "pin", "type": "pin", "label": { "fr": "Code secret", "mg": "Kaody miafina", "en": "PIN" } }
      ],
      "status": "official",
      "sources": [{ "type": "official", "seen": "2026-12-02", "url": "https://services.yas.mg/services/transfert-credit" }],
      "note": "150 Ar par transfert. …"
    }
  ]
}
```

- `code` : ce qui se compose ; les `{champs}` sont remplis au moment de lancer le code.
- `dial` : `ussd`, ou `call` pour un numéro court composé comme un appel (Orange : `109*2*1000`).
- `kind` : `check` (lit un solde, un numéro), `menu` (ouvre un menu à suivre à
  l'écran) ou `action` (fait quelque chose : `confirm` vaut alors `true`).
- `fields[].type` : `pin` (secret), `phone`, `amount` (en ariary) ou `number`.
- `offer` (forfaits) : `price` en ariary TTC, `includes` tels que l'opérateur les
  écrit, `validity` (`24h`, `48h`, `7d`, `30d`…). Un prix peut changer :
  l'opérateur le rappelle avant de débiter.
- `category` : la section d'affichage. Les sections `money…` sont celles du
  service d'argent mobile de l'opérateur (`operators[].money`).
- `mccMnc` et `prefixes` permettent de retrouver l'opérateur d'une carte SIM.
- `title` et les libellés sont en français, en malgache et en anglais.
- `updatedAt` est la date du dernier changement d'un code, et `checkedAt` celle
  de la dernière vérification complète des pages officielles.

## Comment ça marche

| Dossier | Écrit par | Contient |
|---|---|---|
| [`sources/`](sources) | des personnes | un fichier par opérateur : ses codes, nommés en trois langues |
| [`scraped/`](scraped) | les robots | ce qu'ils lisent chaque jour : les forfaits de Yas et d'Orange, la liste « Codes utiles » d'Orange |
| [`state.json`](state.json) | les robots | depuis quand un code écrit à la main n'est plus sur ses pages officielles |
| [`codes.json`](codes.json) | `ussd_codes.build` | le catalogue publié, fait des trois : ne jamais le modifier à la main |

Un code présent à la fois dans `sources/` et `scraped/` garde son nom et sa
description écrits à la main ; le robot ne lui apporte que le prix, le contenu
du forfait et ses sources.

[`.github/workflows/update.yml`](.github/workflows/update.yml) tourne chaque
jour (et à la demande depuis l'onglet *Actions*) :

1. il lance les tests ;
2. **les robots relisent les forfaits et les listes de codes** sur les sites des
   opérateurs, avec un robot identifié (`TeleCardUssdCodesBot`) qui respecte
   `robots.txt` et attend une seconde entre deux pages. Un forfait nouveau est
   ajouté, un prix ou un contenu changé est mis à jour, une offre retirée
   disparaît ;
3. **chaque code écrit à la main est cherché sur ses pages officielles.** Un code
   absent de toutes ses pages trois jours de suite est retiré du catalogue, et
   revient le jour où il réapparaît ;
4. `codes.json` est reconstruit et publié. `updatedAt` ne change que si un code
   change ; `checkedAt` change chaque jour où tous les sites ont été lus ;
5. un code vu sur une page officielle, mais ni décrit ni écarté, ouvre une issue
   « Nouveaux codes à classer ». Il faut lui donner un nom en trois langues, ce
   qu'un robot ne sait pas faire sans se tromper.

Les robots ne peuvent pas casser le catalogue :

- si un site ne répond pas, ou si un robot trouve moins de la moitié de ce qu'il
  trouvait la veille, **la liste de la veille est gardée** ;
- si une page perd d'un coup la plupart de ses codes, c'est qu'elle a été
  refaite : ses codes ne sont pas retirés ;
- ce qu'écrit un robot passe par les mêmes règles de sécurité qu'un code écrit à
  la main.

Chaque page est essayée trois fois, avec de la patience : certains sites sont
lents. Un problème qui dure encore le lendemain marque l'exécution en échec, et
GitHub envoie un e-mail ; le résumé de chaque exécution les liste tous, dès le
premier jour.

## Proposer un code

- **Le plus simple** : [ouvrir une issue « Proposer un code »](../../issues/new?template=nouveau-code.yml).
  Écrivez `{pin}` à la place de votre code secret, et `{numero}` à la place d'un
  numéro. N'écrivez jamais votre vrai code secret.
- **Directement** : ajoutez une entrée dans `sources/<opérateur>.json`, lancez
  `python -m ussd_codes.build`, puis ouvrez une pull request avec `codes.json`.
  Les forfaits de Yas et d'Orange n'ont pas besoin de vous : les robots les
  suivent.
  Pour un code essayé sur votre téléphone, la source s'écrit
  `{"type": "tested", "seen": "AAAA-MM-JJ"}`.

## Codes écartés

[`excluded.json`](excluded.json) liste les codes trouvés et laissés de côté
exprès, chacun avec sa raison et sa source :

- les codes du téléphone (renvoi d'appel, IMEI), qui ne sont pas des services
  de l'opérateur ;
- un gabarit d'un autre opérateur (Tigo, Tanzanie) resté sur des pages de yas.mg ;
- des codes de sites qui se contredisent, ou qui contredisent l'opérateur ;
- des achats et des envois donnés par une seule source non officielle ;
- des offres qui ne sont plus proposées.

## Maintenance

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q                  # tests, hors ligne
python -m ussd_codes.update          # robots + vérification + codes.json, comme chaque jour
python -m ussd_codes.build           # sources/ + scraped/ -> codes.json, sans réseau
python -m ussd_codes.build --check   # valide codes.json, et vérifie qu'il suit les fichiers
```

## Licence

Copyright (C) 2026 Elsy Charles.

* **Données** : `codes.json`, `sources/*.json`, `scraped/*.json` et `excluded.json` sont des
  données ouvertes sous licence [CC BY-SA 4.0](LICENSE-DATA). Vous pouvez les
  réutiliser, y compris commercialement, en citant « TeleCard USSD codes,
  https://github.com/elsycharles/telecard-ussd-codes » et en partageant vos
  données dérivées sous la même licence. Ces deux mentions figurent aussi dans
  `codes.json` (`license`, `attribution`).
* **Code** : `ussd_codes/` et `tests/` sont des logiciels libres sous
  [GNU General Public License v3.0](LICENSE) ou toute version ultérieure.

Les codes sont fournis tels quels, sans garantie : un opérateur peut les changer
à tout moment. Vérifiez le montant avant de valider une opération. Yas, MVola,
Orange, Orange Money, Airtel et Airtel Money sont des marques de leurs
propriétaires respectifs. Ce projet n'est affilié à aucun opérateur.
