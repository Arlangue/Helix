SNPedia gene detail index

Each letter file contains detailed gene records for genes beginning with that letter. The underscore file contains symbols that do not begin with a letter. index.json maps each gene symbol to its partition and variant count.

The optional name field in index.json contains the English HGNC approved name. Previous symbols are used only when they identify a single approved gene and do not match a current approved symbol.
Source: HGNC complete approved dataset (https://www.genenames.org/download/statistics-and-files/), released under CC0 (https://www.genenames.org/about/license/).
To refresh the names, run python scripts/build_gene_reference.py --hgnc PATH_TO_HGNC_COMPLETE_SET_TSV. A rebuild without the TSV retains names already present in the index.

Gene records include SNPedia page links, rsIDs, chromosome and position, assembly, orientation when available, reference allele, minor allele frequency when available, and genotype-specific magnitude, repute, and summary annotations.

Source snapshot: genomics-commons/snpedia, scraped 2026-05-20 from SNPedia.
License: Creative Commons Attribution-NonCommercial-ShareAlike 3.0 (CC BY-NC-SA 3.0).
Magnitude is SNPedia's community-curated measure of interest, not a medical risk score. The snapshot can be incomplete or out of date.
