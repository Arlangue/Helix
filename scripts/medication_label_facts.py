"""Extract narrow, explicit pharmacokinetic statements from matched SPL labels."""
import re
import unicodedata


GENE = r"(?:CYP\d+[A-Z]\d+[A-Z]?|UGT\d+[A-Z]\d+|CES[12]|NAT[12])"
SALT = r"(?: hydrochloride| sodium| potassium| maleate| mesylate| fumarate| besylate| sulfate| tartrate)?"
RULES = (
    (r"(?:is|was) (?:primarily |mainly |largely )?(?:eliminated|excreted) unchanged in (?:the )?urine",
     "The label reports urinary excretion of the unchanged drug.",
     "La notice décrit une excrétion urinaire du médicament sous forme inchangée."),
    (r"(?:is|was) (?:not (?:appreciably |significantly )?metabolized|"
     r"only minimally metabolized|minimally metabolized|not subject to (?:significant )?metabolism)",
     "The label describes little or no metabolism.",
     "La notice décrit un métabolisme faible ou absent."),
    (r"(?:does not undergo|undergoes no) (?:hepatic )?metabolism",
     "The label reports no metabolism for the stated pathway.",
     "La notice indique une absence de métabolisme pour la voie décrite."),
    (r"(?:is|was) (?:primarily |mainly |extensively |rapidly )?metabolized in (?:the )?liver|"
     r"undergoes (?:extensive |rapid |significant )?hepatic metabolism",
     "The label describes metabolism in the liver.",
     "La notice décrit un métabolisme hépatique."),
    (r"(?:is|was) (?:primarily |mainly |predominantly |extensively )?metabolized by (?:the )?"
     r"(?:process of )?(?:glucuronidation|glucuronic acid conjugation)",
     "The label describes metabolism by glucuronidation.",
     "La notice décrit un métabolisme par glucuronidation."),
    (r"(?:is|was) (?:extensively |rapidly |primarily )?metabolized by (?:the )?hydrolysis",
     "The label describes metabolism by hydrolysis.",
     "La notice décrit un métabolisme par hydrolyse."),
    (r"(?:is|was) (?:extensively |rapidly |primarily |largely )?metabolized to (?:its |an |the )?active metabolite",
     "The label reports conversion to an active metabolite.",
     "La notice décrit la formation d’un métabolite actif."),
    (r"(?:is|was) (?:primarily |predominantly |mainly )?(?:eliminated|excreted) (?:renally|"
     r"(?:in|via|through) (?:the )?(?:urine|kidneys|renal route))",
     "The label documents renal elimination.",
     "La notice documente une élimination rénale."),
    (r"(?:is|was) (?:rapidly |extensively )metabolized\b",
     "The label describes extensive or rapid metabolism.",
     "La notice décrit un métabolisme important ou rapide."),
)


def label_facts(ingredient, label, source):
    if not label or label.get("status") != "label":
        return []
    subject = re.escape(ingredient).replace(r"\ ", r"[ -]+") + SALT
    text = " ".join(label["text"].split())
    route = label.get("routes", [])
    claims = []
    sentences = re.split(r"(?<=[.!?]) (?=[A-Z\d])", text)
    for sentence in sentences:
        # A match must name the ingredient and positively assert its own
        # transformation. Interaction mentions and uncertain claims stay links.
        if re.search(r"\b(?:inhibits?|induces?|may|might|coadminist\w*|co-administ\w*|"
                     r"co-administration|compared|interaction|unlikely|not known|may not)\b", sentence, re.I):
            continue
        for expression, english, french in RULES:
            if re.search(rf"\b{subject} (?:{expression})\b", sentence, re.I):
                claims.append({"type": "metabolism", "en": english, "fr": french,
                               "source": source, "route": route, "fromLabel": True})
                break
        enzyme = re.search(
            rf"\b{subject} (?:is|was) (?:primarily |mainly |predominantly |"
            rf"extensively |largely )?metabolized (?:in vitro )?(?:by|via) (?:the )?(?:enzyme )?({GENE})\b",
            sentence, re.I,
        )
        if enzyme:
            gene = enzyme[1].upper()
            laboratory = "in vitro" in sentence.casefold()
            claims.append({
                "type": "research" if laboratory else "metabolism",
                "gene": gene, "source": source, "route": route, "fromLabel": True,
                "en": "The label reports in vitro evidence of metabolism by this enzyme."
                if laboratory else "The label identifies this enzyme as contributing to metabolism.",
                "fr": "La notice rapporte des données in vitro sur le métabolisme par cette enzyme."
                if laboratory else "La notice indique que cette enzyme contribue au métabolisme.",
            })
    return list({(claim["type"], claim.get("gene"), claim["en"]): claim for claim in claims}.values())


FR_RULES = (
    (r"(?:est |sont )?(?:elimine|excrete)e?s? (?:principalement )?"
     r"(?:sous forme inchangee|inchangee?s?) dans les urines",
     "The French product information describes urinary excretion of the unchanged drug.",
     "Le résumé des caractéristiques décrit une excrétion urinaire du médicament inchangé."),
    (r"n['’](?:est pas metabolisee?|est que faiblement metabolisee?|"
     r"est pratiquement pas metabolisee?|subit pas de metabolisme)",
     "The French product information describes little or no metabolism.",
     "Le résumé des caractéristiques décrit un métabolisme faible ou absent."),
    (r"(?:est |sont )?(?:principalement |largement |fortement |rapidement )?"
     r"metabolisee?s? (?:au niveau hepatique|par le foie|dans le foie)",
     "The French product information describes hepatic metabolism.",
     "Le résumé des caractéristiques décrit un métabolisme hépatique."),
    (r"(?:est |sont )?(?:principalement )?metabolisee?s? par (?:une )?(?:glucuronidation|glucuroconjugaison)",
     "The French product information describes glucuronide formation.",
     "Le résumé des caractéristiques décrit une glucuroconjugaison."),
    (r"(?:est |sont )?(?:principalement |rapidement )?metabolisee?s? par (?:une )?hydrolyse",
     "The French product information describes hydrolysis.",
     "Le résumé des caractéristiques décrit une hydrolyse."),
    (r"(?:est |sont )?(?:principalement )?(?:metabolise|transforme|converti)e?s? en (?:un |son )?metabolite actif",
     "The French product information documents conversion to an active metabolite.",
     "Le résumé des caractéristiques décrit la formation d’un métabolite actif."),
    (r"(?:est |sont )?(?:principalement )?(?:elimine|excrete)e?s? "
     r"(?:dans les urines|par voie urinaire|par voie renale)",
     "The French product information documents renal elimination.",
     "Le résumé des caractéristiques décrit une élimination rénale."),
    (r"(?:est |sont )?(?:largement|fortement|rapidement|presque entierement) metabolisee?s?",
     "The French product information describes extensive or rapid metabolism.",
     "Le résumé des caractéristiques décrit un métabolisme important ou rapide."),
)


def french_facts(names, label, source):
    if not label or label.get("status") != "label" or label.get("source") != source:
        return []

    def unaccent(value):
        return "".join(char for char in unicodedata.normalize("NFD", value.casefold())
                       if not unicodedata.combining(char))

    subjects = "|".join(re.escape(unaccent(name)) for name in sorted(set(names)))
    claims = {}
    for paragraph in label["paragraphs"]:
        for clause in re.split(r"(?<=[.!?;])\s+", unaccent(paragraph)):
            if re.search(r"\b(?:inhibiteur|inducteur|coadministr|co-administr|interaction|"
                         r"probablement|susceptible|pourrait|peut)\w*\b", clause):
                continue
            for rule, english, french in FR_RULES:
                if re.search(rf"\b(?:{subjects}) (?:{rule})\b", clause):
                    claims[english] = {"type": "metabolism", "source": source, "en": english,
                                       "fr": french, "fromLabel": True}
                    break
            if enzyme := re.search(
                rf"\b(?:{subjects}) est (?:principalement |largement )?metabolisee? "
                rf"(?:in vitro )?par (?:l['’]isoenzyme |le |l['’]enzyme )?({GENE})\b",
                clause, re.I,
            ):
                gene = enzyme[1].upper()
                laboratory = "in vitro" in clause
                claims[gene] = {
                    "type": "research" if laboratory else "metabolism",
                    "source": source, "gene": gene, "fromLabel": True,
                    "en": "The French product information cites in vitro evidence for this enzyme."
                    if laboratory else "The French product information identifies this enzyme as contributing to metabolism.",
                    "fr": "Le résumé des caractéristiques cite des données in vitro sur cette enzyme."
                    if laboratory else "Le résumé des caractéristiques indique que cette enzyme contribue au métabolisme.",
                }
    return list(claims.values())
