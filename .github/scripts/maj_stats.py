"""Met à jour docs/app/stats.json avec les derniers tirages EuroMillions.

Lancé automatiquement par .github/workflows/stats.yml après chaque tirage
(mardi et vendredi soir). Ne touche à rien si aucun nouveau tirage n'est trouvé.

Sources (site officiel de la National Lottery, Royaume-Uni — mêmes tirages
EuroMillions que partout en Europe) :
  1) le flux XML du dernier tirage ;
  2) la page d'historique (environ 180 derniers jours), pour rattraper
     automatiquement un tirage manqué.
Seuls les tirages plus récents que le dernier déjà compté sont ajoutés.
"""
import datetime as dt
import json
import pathlib
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

FICHIER = pathlib.Path("docs/app/stats.json")
XML_UK = "https://www.national-lottery.co.uk/results/euromillions/draw-history/csv"
HTML_UK = "https://www.national-lottery.co.uk/results/euromillions/draw-history"
AUJOURDHUI = dt.date.today().isoformat()


def telecharger(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) etoiles-dor-stats"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def valide(t):
    n, e = t["numeros"], t["etoiles"]
    return (len(n) == 5 and len(set(n)) == 5 and all(1 <= x <= 50 for x in n)
            and len(e) == 2 and len(set(e)) == 2 and all(1 <= x <= 12 for x in e)
            and "2004-02-13" <= t["date"] <= AUJOURDHUI)


def depuis_xml(texte):
    racine = ET.fromstring(texte)
    tirages = []
    for jeu in racine.iter("game"):
        date = jeu.findtext("draw/draw-date")
        balls = jeu.find("balls")
        if not date or balls is None:
            continue
        t = {
            "date": date.strip()[:10],
            "numeros": sorted(int(b.text) for b in balls.findall("ball")),
            "etoiles": sorted(int(b.text) for b in balls.findall("bonus-ball")
                              if b.get("type", "luckystar") == "luckystar"),
            "no": int(jeu.findtext("draw/draw-number") or 0),
        }
        if valide(t):
            tirages.append(t)
    return tirages


def depuis_html(texte):
    """Chaque tirage : date (« Fri 04 Dec 2026 »), 5 numéros puis 2 étoiles, puis « drawNo=… »."""
    tirages = []
    blocs = re.split(r'drawDate">', texte)[1:]
    for bloc in blocs:
        m = re.match(r"\s*([A-Za-z]{3} \d{1,2} [A-Za-z]{3} \d{4})\s*<", bloc)
        if not m:
            continue
        nums = [int(x) for x in re.findall(r'_number">\s*(\d{1,2})\s*<', bloc)][:7]
        no = re.search(r"drawNo=(\d+)", bloc)
        if len(nums) < 7:
            continue
        t = {
            "date": dt.datetime.strptime(m.group(1), "%a %d %b %Y").date().isoformat(),
            "numeros": sorted(nums[:5]),
            "etoiles": sorted(nums[5:7]),
            "no": int(no.group(1)) if no else 0,
        }
        if valide(t):
            tirages.append(t)
    return tirages


def main():
    stats = json.loads(FICHIER.read_text(encoding="utf-8"))
    trouves = {}

    for nom, url, lire in (("flux XML", XML_UK, depuis_xml), ("historique", HTML_UK, depuis_html)):
        try:
            liste = lire(telecharger(url))
            print(f"{nom} : {len(liste)} tirage(s) lu(s)"
                  + (f", du {min(t['date'] for t in liste)} au {max(t['date'] for t in liste)}" if liste else ""))
            for t in liste:
                deja = trouves.get(t["date"])
                if deja and (deja["numeros"], deja["etoiles"]) != (t["numeros"], t["etoiles"]):
                    print(f"  ⚠ sources en désaccord pour le {t['date']} : tirage ignoré")
                    trouves[t["date"]] = None
                elif t["date"] not in trouves:
                    trouves[t["date"]] = t
        except Exception as err:
            print(f"{nom} indisponible :", err)

    nouveaux = sorted((t for d, t in trouves.items() if t and d > stats["maj"]), key=lambda t: t["date"])
    if not nouveaux:
        print("Pas de nouveau tirage : rien n'est modifié.")
        return

    num, eto = list(stats["numeros"]), list(stats["etoiles"])
    for t in nouveaux:
        for x in t["numeros"]:
            num[x - 1] += 1
        for x in t["etoiles"]:
            eto[x - 1] += 1
        print(f"  + {t['date']} : {t['numeros']} étoiles {t['etoiles']}")

    total = stats["tirages"] + len(nouveaux)
    dernier = nouveaux[-1]
    if dernier["no"] and dernier["no"] != total:
        print(f"  ⚠ {total} tirages comptés mais le tirage officiel porte le n° {dernier['no']}"
              " (un tirage a peut-être été manqué)")

    stats.update({
        "maj": dernier["date"],
        "tirages": total,
        "numeros": num,
        "etoiles": eto,
        "dernier": {"date": dernier["date"], "numeros": dernier["numeros"], "etoiles": dernier["etoiles"]},
        "source": "national-lottery.co.uk",
    })
    FICHIER.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"stats.json mis à jour : {total} tirages, dernier le {dernier['date']}")


if __name__ == "__main__":
    try:
        main()
    except Exception as err:  # ne jamais casser le site : on laisse le fichier tel quel
        print("Erreur inattendue, rien n'est modifié :", err)
        sys.exit(0)
