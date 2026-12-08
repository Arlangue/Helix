from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATABASE = PROJECT_ROOT / "data" / "snpedia.sqlite"
OUTPUT_DIR = PROJECT_ROOT / "data" / "genes"


def template_fields(content: str, template_name: str) -> dict[str, str]:
    match = re.search(rf"\{{\{{{template_name}\s*\|(.*?)\}}\}}", content, re.DOTALL)
    if not match:
        return {}

    fields = {}
    for line in match.group(1).splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            fields[key.strip().lstrip("|").lower()] = value.strip()
    return fields


def gene_partition(gene: str) -> str:
    first = gene[:1].upper()
    return first if first.isalpha() else "_"


def load_hgnc_names(path: Path) -> dict[str, str]:
    names: dict[str, str] = {}
    previous_symbols: dict[str, set[str]] = defaultdict(set)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            if row["status"] != "Approved":
                continue
            symbol, name = row["symbol"], row["name"]
            names[symbol.upper()] = name
            for previous in row["prev_symbol"].split("|"):
                if previous:
                    previous_symbols[previous.upper()].add(symbol)
    for previous, symbols in previous_symbols.items():
        if previous not in names and len(symbols) == 1:
            names[previous] = names[next(iter(symbols)).upper()]
    return names


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hgnc", type=Path, help="Local HGNC complete-set TSV")
    args = parser.parse_args()
    if not DATABASE.exists():
        raise SystemExit(f"SNPedia database is missing: {DATABASE}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    index_path = OUTPUT_DIR / "index.json"
    if args.hgnc:
        names = load_hgnc_names(args.hgnc)
    elif index_path.exists():
        existing_index = json.loads(index_path.read_text(encoding="utf-8"))
        names = {gene.upper(): entry["name"] for gene, entry in existing_index.items() if entry.get("name")}
    else:
        names = {}

    connection = sqlite3.connect(DATABASE)
    gene_data: dict[str, dict[str, dict]] = defaultdict(dict)
    genes_by_rsid: dict[str, list[str]] = defaultdict(list)

    for title, content in connection.execute("SELECT title, content FROM pages WHERE category = 'snp'"):
        fields = template_fields(content, "Rsnum")
        match = re.search(r"(?i)^rs(\d+)$", title)
        if not fields or not match:
            continue

        genes = fields.get("gene", fields.get("gene_s", ""))
        symbols = sorted({symbol.strip() for symbol in re.split(r"[,/]", genes) if symbol.strip()})
        if not symbols:
            continue

        rsid = f"rs{match.group(1)}"
        variant = {
            "rsid": rsid,
            "chromosome": fields.get("chromosome", ""),
            "position": fields.get("position", ""),
            "assembly": fields.get("assembly", ""),
            "orientation": fields.get("stabilizedorientation", fields.get("orientation", "")),
            "referenceAllele": fields.get("referenceallele", ""),
            "minorAlleleFrequency": fields.get("gmaf", ""),
            "source": f"https://www.snpedia.com/index.php/Rs{match.group(1)}",
            "genotypes": [],
        }
        for symbol in symbols:
            gene_data[symbol][rsid] = dict(variant)
            genes_by_rsid[rsid].append(symbol)

    genotype_count = 0
    for title, content in connection.execute("SELECT title, content FROM pages WHERE category = 'genotype'"):
        match = re.fullmatch(r"(?i)rs(\d+)\(([ACGT]+);([ACGT]+)\)", title)
        if not match:
            continue
        rsid = f"rs{match.group(1)}"
        fields = template_fields(content, "Genotype")
        if not fields:
            continue

        genotype = {
            "alleles": [match.group(2).upper(), match.group(3).upper()],
            "magnitude": fields.get("magnitude", "0"),
            "repute": fields.get("repute", ""),
            "summary": fields.get("summary", ""),
            "source": f"https://www.snpedia.com/index.php/Rs{match.group(1)}%28{match.group(2)}%3B{match.group(3)}%29",
        }
        for gene in genes_by_rsid.get(rsid, []):
            gene_data[gene][rsid]["genotypes"].append(genotype)
            genotype_count += 1

    partitions: dict[str, dict[str, dict]] = defaultdict(dict)
    for gene, variants in gene_data.items():
        ordered_variants = sorted(variants.values(), key=lambda item: int(item["position"]) if item["position"].isdigit() else 0)
        for variant in ordered_variants:
            variant["genotypes"].sort(
                key=lambda item: float(item["magnitude"] or 0), reverse=True
            )
        partitions[gene_partition(gene)][gene] = {
            "gene": gene,
            "source": f"https://www.snpedia.com/index.php/{gene}",
            "variantCount": len(ordered_variants),
            "variants": ordered_variants,
        }

    for partition, genes in partitions.items():
        destination = OUTPUT_DIR / f"{partition}.json"
        destination.write_text(json.dumps(genes, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    index = {
        gene: {
            "partition": gene_partition(gene),
            "variantCount": len(variants),
            "source": f"https://www.snpedia.com/index.php/{gene}",
        }
        for gene, variants in sorted(gene_data.items())
    }
    for gene, entry in index.items():
        if name := names.get(gene.upper()):
            entry["name"] = name
    index_path.write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    connection.close()

    total_variants = sum(len(variants) for variants in gene_data.values())
    print(f"Genes: {len(gene_data)}")
    print(f"Gene-linked variants: {total_variants}")
    print(f"Gene-linked genotype annotations: {genotype_count}")
    print(f"Alphabetical partitions: {len(partitions)}")


if __name__ == "__main__":
    main()
