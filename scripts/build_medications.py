"""Build the public Helix medication catalog using only explicitly supplied data files."""
import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal
import gzip
import json
import re
import tempfile
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit
import zipfile

if __package__:
    from .medication_label_facts import french_facts, label_facts
else:
    from medication_label_facts import french_facts, label_facts


ROOT = Path(__file__).resolve().parents[1]
RANKS = 300
FR_SOURCE = "https://www.assurance-maladie.ameli.fr/etudes-et-donnees/open-medic-depenses-beneficiaires-medicaments"
US_SOURCE = "https://meps.ahrq.gov/mepsweb/data_stats/download_data_files_detail.jsp?cboPufNumber=HC-254A"
CPIC_SOURCE = "https://github.com/cpicpgx/cpic-data/releases/tag/v1.60.0"
DAILYMED = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid="
BDPM = "https://base-donnees-publique.medicaments.gouv.fr/medicament/"
PURPOSES = ROOT / "data" / "medication_purposes.json"


def key(value):
    normalized = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", "".join(
        char for char in normalized if not unicodedata.combining(char)
    )).split())


def ingredient_set(values):
    return tuple(sorted(set(values)))


def french_rxnorm_name(name, names, resolve):
    # Keep an exact identity when available. Alternative spellings and salt
    # forms resolve only when a single RxNorm ingredient remains.
    if exact := resolve(names.get(name, ())):
        return exact
    name = re.sub(r"\b(?:chlorhydrate|dichlorhydrate|bromhydrate|bromure|besilate|"
                  r"hydrogenosulfate|maleate|hemifumarate|fumarate|mesilate|tartrate|"
                  r"succinate|citrate|phosphate|sulfate|acetate) (?:de |d )?", "", name)
    name = re.sub(r"\b(?:sodique|calcique|magnesique|anhydre|hydrate|hydratee|"
                  r"monohydrate|monohydratee|dihydrate|dihydratee|trihydrate|"
                  r"trihydratee|hemihydrate|hemihydratee|sesquihydrate|propanediol)\b", "", name)
    name = " ".join(name.split())
    spellings = {name, name.replace("feno", "pheno")}
    if name.endswith("e"):
        spellings.add(name[:-1])
    if name.startswith("cef"):
        spellings.add(name.replace("cefa", "cepha", 1))
    return resolve(identifier for spelling in sorted(spellings)
                   for identifier in names.get(spelling, ()))


def member(archive, name):
    return archive.open(next(item for item in archive.namelist()
                             if item.rsplit("/", 1)[-1] == name))


def read_rxnorm(path, precise_names=()):
    names = defaultdict(set)
    headings = {}
    types = {}
    related = defaultdict(set)
    codes = defaultdict(set)
    with zipfile.ZipFile(path) as archive:
        with member(archive, "RXNCONSO.RRF") as source:
            for line in source:
                row = line.decode().split("|")
                if row[11] != "RXNORM" or row[16] != "N":
                    continue
                identifier, kind, name = row[0], row[12], row[14]
                names[key(name)].add(identifier)
                if kind in {"IN", "PIN", "MIN", "BN", "SCD", "SBD", "SCDF", "SBDF",
                            "SCDC", "SBDC", "SCDG", "SBDG", "GPCK", "BPCK"}:
                    headings[identifier] = name
                    types[identifier] = kind
        with member(archive, "RXNREL.RRF") as source:
            for line in source:
                row = line.decode().split("|")
                target, origin, relation = row[0], row[4], row[7]
                if target not in types or origin not in types or row[10] != "RXNORM":
                    continue
                if relation in {"has_ingredient", "has_precise_ingredient", "consists_of",
                                "form_of", "has_quantified_form", "tradename_of",
                                "has_form", "has_part", "contains", "has_tradename"}:
                    related[origin, relation].add(target)
        with member(archive, "RXNSAT.RRF") as source:
            for line in source:
                row = line.decode().split("|")
                if row[8] == "NDC" and re.fullmatch(r"\d{11}", row[10]):
                    codes[row[10]].add(row[0])

    def ingredients(identifier, seen=frozenset()):
        if identifier in seen:
            return ()
        if types.get(identifier) == "IN" or (
            types.get(identifier) == "PIN" and key(headings[identifier]) in precise_names
        ):
            return (identifier,)
        seen = seen | {identifier}
        for relation in ("tradename_of", "has_ingredient", "form_of",
                         "has_precise_ingredient", "consists_of", "contains", "has_part"):
            result = ingredient_set(item for target in related[identifier, relation]
                                    for item in ingredients(target, seen))
            if result:
                precise = [
                    item for item in related[identifier, "has_precise_ingredient"]
                    if types[item] == "PIN" and key(headings[item]) in precise_names
                ]
                if relation == "has_ingredient" and precise:
                    bases = {base for item in precise for base in related[item, "form_of"]}
                    return ingredient_set((set(result) - bases) | set(precise))
                return result
        return ()

    def resolve(identifiers):
        options = {result for identifier in identifiers if (result := ingredients(identifier))}
        return next(iter(options)) if len(options) == 1 else ()

    brand_groups = defaultdict(set)
    for identifier, kind in types.items():
        if kind in {"SBD", "BPCK"} and (brand := re.search(r"\[([^\[\]]+)\]$", headings[identifier])):
            group = ingredient_set(key(headings[item]) for item in ingredients(identifier))
            if group:
                brand_groups[brand[1]].add(group)
    brands = defaultdict(set)
    for brand, groups in brand_groups.items():
        for group in groups:
            if not any(set(group) < set(other) for other in groups):
                brands[group].add(brand)

    return names, headings, brands, codes, resolve


def read_us(path, rx, overrides):
    names, headings, _, codes, resolve = rx
    counts = Counter()
    unresolved = Counter()
    cache = {}
    excluded = 0
    with zipfile.ZipFile(path) as archive, member(archive, "h254a.dat") as source:
        for line in source:
            if len(line.rstrip(b"\r\n")) != 586:
                raise ValueError("Unexpected MEPS record width")
            weight = Decimal(line[569:581].decode())
            if weight <= 0:
                continue
            if line[434:435] == b"1":
                excluded += weight
                continue
            generic = line[128:188].decode("latin1").strip()
            reported = line[78:128].decode("latin1").strip()
            ndc = line[188:199].decode().strip()
            signature = generic, reported, ndc
            if signature not in cache:
                mapped = overrides.get(key(generic))
                if mapped is None:
                    identifiers = (resolve(codes.get(ndc, ()))
                                   or resolve(names.get(key(generic), ()))
                                   or resolve(names.get(key(reported), ())))
                    mapped = [key(headings[item]) for item in identifiers]
                cache[signature] = ingredient_set(mapped)
            if group := cache[signature]:
                counts[group] += weight
            else:
                unresolved[generic if not generic.startswith("-") else reported] += weight
    return counts, unresolved, excluded


def read_fr(directory, rx, overrides, package_overrides):
    names, headings, _, _, resolve = rx
    products = {}
    with (directory / "CIS_bdpm.txt").open(encoding="cp1252") as source:
        for line in source:
            row = line.rstrip("\r\n").split("\t")
            products[row[0]] = row[1]
    packages = {}
    with (directory / "CIS_CIP_bdpm.txt").open(encoding="cp1252") as source:
        for line in source:
            row = line.rstrip("\r\n").split("\t")
            packages[row[6]] = row[0]
    composition = defaultdict(lambda: defaultdict(dict))
    with (directory / "CIS_COMPO_bdpm.txt").open(encoding="cp1252") as source:
        for line in source:
            row = line.rstrip("\r\n").split("\t")
            if row[6] in {"SA", "ST"}:
                composition[row[0]][row[7]].setdefault(row[6], set()).add(row[3])

    counts = Counter()
    unresolved = Counter()
    aliases = defaultdict(Counter)
    french = defaultdict(Counter)
    monographs = defaultdict(Counter)
    cache = {}
    with gzip.open(directory / "NB_2025_cip13.CSV.gz", "rt", encoding="latin1") as source:
        for row in csv.DictReader(source, delimiter=";"):
            boxes = int(row["BOITES"])
            product = packages.get(row["CIP13"])
            if product not in composition:
                title = row["l_cip13"]
                mapped = next((ingredients for prefix, ingredients in package_overrides.items()
                               if key(title).startswith(prefix + " ")), None)
                if mapped:
                    counts[ingredient_set(mapped)] += boxes
                else:
                    unresolved[title] += boxes
                continue
            if product not in cache:
                translated = []
                for parts in composition[product].values():
                    for label in sorted(parts.get("ST", parts.get("SA", []))):
                        name = key(label)
                        identifier = french_rxnorm_name(name, names, resolve)
                        canonical = overrides.get(name, key(headings[identifier[0]])
                                                  if len(identifier) == 1 else name)
                        if " / " in canonical:
                            translated.extend((ingredient, ingredient) for ingredient in canonical.split(" / "))
                        else:
                            translated.append((canonical, label))
                cache[product] = translated
            translated = cache[product]
            group = ingredient_set(name for name, _ in translated)
            if not group or any("homeopath" in name for name in group):
                unresolved[row["l_cip13"]] += boxes
                continue
            counts[group] += boxes
            if title := products.get(product):
                alias = re.split(r",\s+", title, maxsplit=1)[0].strip()
                aliases[group][alias] += boxes
            if len(group) == 1 and product.isascii() and product.isdecimal():
                monographs[group[0]][product] += boxes
            for name, label in translated:
                french[name][label] += boxes
    return counts, unresolved, aliases, french, monographs


def cpic_pairs(path):
    tables = defaultdict(list)
    selected = None
    with gzip.open(path, "rt", encoding="utf-8") as source:
        for line in source:
            if line.startswith("COPY "):
                selected = re.match(r"COPY cpic\.(drug|guideline|pair) \((.*)\) FROM stdin;", line)
            elif line.startswith("\\.") and selected:
                selected = None
            elif selected:
                columns = selected[2].split(", ")
                tables[selected[1]].append(dict(zip(columns, line.rstrip("\n").split("\t"), strict=True)))
    drugs = {row["drugid"]: row for row in tables["drug"]}
    guides = {row["id"]: row["url"] for row in tables["guideline"]}
    for pair in tables["pair"]:
        guideline = guides.get(pair["guidelineid"], "")
        if pair["usedforrecommendation"] == "t" and pair["removed"] != "t" and guideline.startswith("https://"):
            yield drugs[pair["drugid"]], pair["genesymbol"], guideline, pair["cpiclevel"]


def ranks(counts):
    return sorted(counts, key=lambda group: (-counts[group], group))[:RANKS]


def build(inputs, curated, purposes):
    rx = read_rxnorm(inputs / "rxnorm.zip", curated.get("preciseRxNormNames", ()))
    _, headings, brands, _, resolve = rx
    us, us_unknown, us_excluded = read_us(inputs / "meps.zip", rx, curated["usNames"])
    fr, fr_unknown, fr_aliases, french, monographs = read_fr(
        inputs, rx, curated["frNames"], curated.get("frPackages", {}),
    )
    entries = {}
    ingredients = {}
    curated_claims = curated.get("claims", {})
    claims = defaultdict(list, {name: list(entries) for name, entries in curated_claims.items()})
    fda = json.loads((ROOT / "data" / "medications_fda.json").read_text(encoding="utf-8"))
    for name, evidence in fda.items():
        claims[name].extend(evidence)
    labels = curated.get("names", {})
    label_file = inputs / "labels.json"
    product_labels = json.loads(label_file.read_text(encoding="utf-8")) if label_file.exists() else {}
    french_label_file = inputs / "labels_fr.json"
    french_labels = json.loads(french_label_file.read_text(encoding="utf-8")) if french_label_file.exists() else {}
    market_data = {}

    for market, counts, unknown, year, unit, source in (
        ("FR", fr, fr_unknown, 2025, "boxes", FR_SOURCE),
        ("US", us, us_unknown, 2024, "fills", US_SOURCE),
    ):
        for rank, group in enumerate(ranks(counts), 1):
            entries.setdefault(group, {})[market] = {"rank": rank, "count": round(counts[group])}
        market_data[market] = {"year": year, "unit": unit, "source": source,
                               "unresolved": round(sum(unknown.values())),
                               "mapped": round(sum(counts.values()))}
        print(market, "unresolved leaders:", [(name, round(count)) for name, count in unknown.most_common(12)])
    market_data["US"]["excludedEquipment"] = round(us_excluded)

    for drug, gene, source, level in cpic_pairs(inputs / "cpic.sql.gz"):
        ids = resolve([drug["rxnormid"]])
        if len(ids) != 1:
            continue
        name = key(headings[ids[0]])
        entries.setdefault((name,), {})
        claim = {"type": "guideline", "gene": gene, "source": source}
        if level in {"A", "B", "C", "D", "A/B", "B/C", "C/D"}:
            claim["level"] = level
        claims[name].append(claim)

    for name in curated.get("otc", []):
        entries.setdefault((name,), {})
    for group in entries:
        for name in group:
            if name in ingredients:
                continue
            pair = labels.get(name, {})
            french_names = french[name]
            fr_name = min(french_names, key=lambda label: (-french_names[label], label)).capitalize() if french_names else None
            ingredients[name] = {
                "en": pair.get("en", name.capitalize()),
                "fr": pair.get("fr", fr_name or pair.get("en", name.capitalize())),
                "purpose": purposes.get(name, {}),
                "claims": sorted(claims[name], key=lambda claim: (claim["type"], claim.get("gene", ""), claim["source"])),
            }
            if products := monographs[name]:
                product = min(products, key=lambda identifier: (-products[identifier], identifier))
                ingredients[name]["monograph"] = {"source": BDPM + product + "/extrait"}
            if (label := product_labels.get(name)) and label.get("status") == "label":
                source = DAILYMED + label["setId"]
                ingredients[name]["label"] = {"source": source, "route": label["routes"],
                                              "date": label.get("date")}
                if not any(claim["type"] == "metabolism" for claim in curated_claims.get(name, ())):
                    ingredients[name]["claims"].extend(label_facts(ingredients[name]["en"], label, source))
            if "monograph" in ingredients[name] and not any(
                claim["type"] == "metabolism" for claim in ingredients[name]["claims"]
            ):
                source = ingredients[name]["monograph"]["source"]
                ingredients[name]["claims"].extend(french_facts(
                    [ingredients[name]["fr"], ingredients[name]["en"], *french_names],
                    french_labels.get(name), source,
                ))
    medications = []
    for group, markets in sorted(entries.items()):
        aliases = {name.split(",")[0] for name, _ in fr_aliases[group].most_common(10)}
        aliases.update(brands[group])
        medications.append({"ingredients": group, "markets": markets,
                            "aliases": sorted(aliases, key=lambda value: (key(value), value)),
                            "otc": len(group) == 1 and group[0] in curated.get("otc", [])})
    ranked = {name for item in medications if item["markets"] for name in item["ingredients"]}
    coverage = {"rankedIngredients": len(ranked),
                "rankedWithMetabolism": sum(any(c["type"] == "metabolism" for c in ingredients[name]["claims"])
                                            for name in ranked),
                "rankedWithGeneEvidence": sum(any(c.get("gene") for c in ingredients[name]["claims"])
                                              for name in ranked),
                "rankedWithProductReference": sum("label" in ingredients[name] or "monograph" in ingredients[name]
                                                  for name in ranked)}
    return {"version": 1, "markets": market_data, "ingredients": ingredients, "medications": medications,
            "coverage": coverage,
            "sources": {"cpic": CPIC_SOURCE, "meps": "HC-254A", "openMedic": "NB_2025_cip13",
                        "rxnorm": "RxNorm_full_prescribe_12072026", "bdpm": "2026-12-08"}}


def validate(snapshot):
    references = snapshot["ingredients"]
    groups = set()
    market_ranks = defaultdict(list)
    for entry in snapshot["medications"]:
        group = tuple(entry["ingredients"])
        if not group or group != ingredient_set(group) or group in groups or not set(group) <= references.keys():
            raise ValueError(f"Invalid medication identity: {group}")
        groups.add(group)
        for market, data in entry["markets"].items():
            if data["count"] <= 0:
                raise ValueError(f"Invalid count for {group}")
            market_ranks[market].append(data["rank"])
    for market in snapshot["markets"]:
        if sorted(market_ranks[market]) != list(range(1, RANKS + 1)):
            raise ValueError(f"Incomplete or duplicated ranks for {market}")
    for ingredient in references.values():
        if not ingredient["en"] or not ingredient["fr"]:
            raise ValueError("Missing ingredient name")
        purpose = ingredient.get("purpose")
        if not isinstance(purpose, dict) or not purpose.get("en") or not purpose.get("fr"):
            raise ValueError(f"Missing ingredient purpose: {ingredient['en']}")
        if any(len(value.split()) > 4 for value in purpose.values()):
            raise ValueError(f"Ingredient purpose is not short: {ingredient['en']}")
        evidence = [*ingredient["claims"], *(ingredient[field] for field in ("label", "monograph")
                                             if field in ingredient)]
        for item in evidence:
            source = urlsplit(item["source"])
            if source.scheme != "https" or not source.hostname or source.username:
                raise ValueError("Evidence requires a direct HTTPS source")
        for claim in ingredient["claims"]:
            if claim["type"] not in {"metabolism", "transport", "guideline", "regulator", "research"}:
                raise ValueError("Unknown evidence type")
            if claim.get("gene") and not re.fullmatch(r"[A-Z][A-Z0-9-]+", claim["gene"]):
                raise ValueError("Invalid HGNC symbol")
            if claim["type"] in {"guideline", "regulator", "research", "transport"} and not claim.get("gene"):
                raise ValueError("Gene evidence requires a gene")
            if bool(claim.get("en")) != bool(claim.get("fr")):
                raise ValueError("Missing evidence translation")


def publish(snapshot, output):
    validate(snapshot)
    contents = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False, suffix=".tmp") as pending:
        path = Path(pending.name)
    try:
        path.write_text(contents, encoding="utf-8")
        path.replace(output)
    finally:
        path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--curated", type=Path, default=ROOT / "data" / "medications_curated.json")
    parser.add_argument("--purposes", type=Path, default=PURPOSES)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "medications.json")
    args = parser.parse_args()
    snapshot = build(args.inputs, json.loads(args.curated.read_text(encoding="utf-8")),
                     json.loads(args.purposes.read_text(encoding="utf-8")))
    publish(snapshot, args.output)


if __name__ == "__main__":
    main()
