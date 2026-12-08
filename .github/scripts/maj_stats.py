"""Met à jour docs/app/stats.json avec les derniers tirages EuroMillions.

Lancé automatiquement par .github/workflows/stats.yml après chaque tirage
(mardi et vendredi soir). Ne touche à rien si aucun nouveau tirage n'est trouvé.

1) Source principale : l'API publique euromillions.api.pedromealha.dev, qui donne
   tout l'historique depuis 2004 -> on recalcule les fréquences entièrement.
2) Secours : le fichier CSV de la National Lottery (Royaume-Uni), qui donne les
   ~180 derniers jours -> on ajoute seulement les tirages manquants.
"""
import csv
import datetime as dt
import io
import json
import pathlib
import sys
import urllib.request

FICHIER = pathlib.Path("docs/app/stats.json")
API = "https://euromillions.api.pedromealha.dev/v1/draws"
CSV_UK = "https://www.national-lottery.co.uk/results/euromillions/draw-history/csv"
AUJOURDHUI = dt.date.today().isoformat()


def telecharger(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (etoiles-dor stats)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8-sig")


def valide(t):
    n, e = t["numeros"], t["etoiles"]
    return (len(n) == 5 and len(set(n)) == 5 and all(1 <= x <= 50 for x in n)
            and len(e) == 2 and len(set(e)) == 2 and all(1 <= x <= 12 for x in e)
            and "2004-02-13" <= t["date"] <= AUJOURDHUI)


def premiere_cle(d, cles):
    for c in cles:
        if c in d:
            return d[c]
    raise KeyError(cles)


def depuis_api():
    data = json.loads(telecharger(API))
    if isinstance(data, dict):
        data = premiere_cle(data, ("draws", "data", "results"))
    tirages = []
    for d in data:
        t = {
            "date": str(premiere_cle(d, ("date", "draw_date")))[:10],
            "numeros": sorted(int(x) for x in premiere_cle(d, ("numbers", "balls"))),
            "etoiles": sorted(int(x) for x in premiere_cle(d, ("stars", "lucky_stars"))),
        }
        if valide(t):
            tirages.append(t)
    return tirages


def lire_date(texte):
    texte = texte.strip()
    for f in ("%d-%b-%Y", "%a %d %b %Y", "%d %b %Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(texte, f).date().isoformat()
        except ValueError:
            pass
    raise ValueError(texte)


def depuis_csv_uk():
    lignes = csv.DictReader(io.StringIO(telecharger(CSV_UK)))
    tirages = []
    for l in lignes:
        l = {k.strip(): v for k, v in l.items() if k}
        t = {
            "date": lire_date(l["DrawDate"]),
            "numeros": sorted(int(l[f"Ball {i}"]) for i in range(1, 6)),
            "etoiles": sorted(int(l[f"Lucky Star {i}"]) for i in range(1, 3)),
        }
        if valide(t):
            tirages.append(t)
    return tirages


def compter(tirages):
    num, eto = [0] * 50, [0] * 12
    for t in tirages:
        for x in t["numeros"]:
            num[x - 1] += 1
        for x in t["etoiles"]:
            eto[x - 1] += 1
    return num, eto


def main():
    stats = json.loads(FICHIER.read_text(encoding="utf-8"))
    nouveau = None

    # 1) Historique complet : recalcul exact.
    try:
        tous = {t["date"]: t for t in depuis_api()}
        if len(tous) >= 1990:
            tirages = [tous[k] for k in sorted(tous)]
            num, eto = compter(tirages)
            nouveau = {"maj": tirages[-1]["date"], "tirages": len(tirages),
                       "numeros": num, "etoiles": eto, "dernier": tirages[-1],
                       "source": "euromillions.api.pedromealha.dev"}
            print(f"API : {len(tirages)} tirages, dernier le {tirages[-1]['date']}")
        else:
            print(f"API : seulement {len(tous)} tirages, ignorée")
    except Exception as err:  # la source de secours prend le relais
        print("API indisponible :", err)

    # 2) Secours : on ajoute les tirages plus récents que le dernier pris en compte.
    if nouveau is None:
        try:
            manquants = sorted((t for t in depuis_csv_uk() if t["date"] > stats["maj"]),
                               key=lambda t: t["date"])
            print(f"CSV UK : {len(manquants)} nouveau(x) tirage(s)")
            if manquants:
                num, eto = compter(manquants)
                nouveau = {"maj": manquants[-1]["date"],
                           "tirages": stats["tirages"] + len(manquants),
                           "numeros": [a + b for a, b in zip(stats["numeros"], num)],
                           "etoiles": [a + b for a, b in zip(stats["etoiles"], eto)],
                           "dernier": manquants[-1],
                           "source": "national-lottery.co.uk"}
        except Exception as err:
            print("CSV UK indisponible :", err)

    if nouveau is None:
        print("Pas de nouveau tirage disponible : rien n'est modifié.")
        sys.exit(0)
    if nouveau["maj"] < stats["maj"]:
        print("Les données trouvées sont plus anciennes que le fichier : rien n'est modifié.")
        sys.exit(0)
    if {k: v for k, v in nouveau.items() if k != "source"} == {k: v for k, v in stats.items() if k != "source"}:
        print("Déjà à jour.")
        sys.exit(0)

    FICHIER.write_text(json.dumps(nouveau, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"stats.json mis à jour : {nouveau['tirages']} tirages, dernier le {nouveau['maj']}")


if __name__ == "__main__":
    main()
