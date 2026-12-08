"""Collect candidate evidence from single-ingredient US structured product labels."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

if __package__:
    from .build_medications import key
else:
    from build_medications import key


GENERIC_SALT = (
    r"(?:(?: hydro(?:chloride|bromide)| sodium| calcium| magnesium| maleate| mesylate|"
    r" phosphate| fumarate| besylate| sulfate| succinate| tartrate| citrate|"
    r" (?:mono|di|tri|hemi|sesqui)?hydrate))*"
)


def collect(task):
    ingredient, name = task
    phrase = name.upper().replace('"', "")
    search = f'openfda.generic_name:"{phrase}" AND _exists_:pharmacokinetics'
    url = "https://api.fda.gov/drug/label.json?" + urlencode({"search": search, "limit": 4})
    for attempt in range(3):
        try:
            with urlopen(url, timeout=12) as result:
                labels = json.load(result)["results"]
            break
        except HTTPError as error:
            if error.code == 404:
                return ingredient, {"status": "no-result"}
            if error.code != 429 and error.code < 500:
                return ingredient, {"status": f"HTTP {error.code}"}
        except (URLError, TimeoutError):
            pass
        time.sleep(2**attempt)
    else:
        return ingredient, {"status": "unavailable"}

    match = re.compile(re.escape(key(name)) + GENERIC_SALT)
    for label in labels:
        identifiers = label.get("openfda", {})
        substances = identifiers.get("substance_name", [])
        if len(substances) != 1 or not match.fullmatch(key(substances[0])):
            continue
        routes = identifiers.get("route", [])
        setid = label.get("set_id", "")
        if re.fullmatch(r"[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}", setid):
            return ingredient, {"status": "label", "setId": setid, "routes": routes,
                                "date": label.get("effective_time"),
                                "text": " ".join(label["pharmacokinetics"])}
    return ingredient, {"status": "identity-unconfirmed"}


class SectionText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paragraphs = []
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in {"p", "li", "tr", "h2", "h3", "h4", "br"}:
            if text := " ".join(" ".join(self.parts).split()):
                self.paragraphs.append(text)
            self.parts.clear()


def collect_french(task):
    ingredient, source = task
    if not re.fullmatch(r"https://base-donnees-publique\.medicaments\.gouv\.fr/medicament/\d+/extrait", source):
        return ingredient, {"status": "invalid-source"}
    try:
        with urlopen(source, timeout=16) as result:
            html = result.read(3_000_000).decode("utf-8")
    except (URLError, TimeoutError, UnicodeDecodeError):
        return ingredient, {"status": "unavailable"}
    heading = re.search(r'<[^>]+\b(?:id|name)=["\']RcpPropPharmacocinetiques["\'][^>]*>', html, re.I)
    if not heading:
        return ingredient, {"status": "section-missing"}
    section = html[heading.end():]
    stop = re.search(r'<(?:span|a)\s+(?:id|name)=["\'](?:5\.3\.|RcpDonneesSecurite)|>\s*5\.3\.', section, re.I)
    if not stop:
        return ingredient, {"status": "section-missing"}
    parser = SectionText()
    parser.feed(section[:stop.start()])
    return ingredient, {"status": "label", "source": source, "paragraphs": parser.paragraphs}


def collect_into(tasks, output, collector):
    cache = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}
    pending = [(name, value) for name, value in tasks
               if name not in cache or cache[name]["status"] == "unavailable"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for index, (name, result) in enumerate(pool.map(collector, pending), 1):
            cache[name] = result
            if index % 20 == 0:
                output.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
                print(f"{index}/{len(pending)}", flush=True)
    output.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fr-output", type=Path)
    args = parser.parse_args()
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    ingredients = snapshot["ingredients"].items()
    collect_into([(name, item["en"]) for name, item in ingredients], args.output, collect)
    if args.fr_output:
        collect_into([(name, item["monograph"]["source"]) for name, item in ingredients
                      if "monograph" in item], args.fr_output, collect_french)


if __name__ == "__main__":
    main()
