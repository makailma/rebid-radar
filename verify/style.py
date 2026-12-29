"""Check V10, the style lint (SPEC.md section 9, and the Website section of BUILD_PACK.md).

It reads page copy: the pieces of text a page shows once record quotes are taken out. It is a floor. It finds words
and shapes, not weak writing. The site review covers the rest.
"""
from __future__ import annotations

import re
import unicodedata

QUOTE = "\ufffc"  # stands where a record quote was

# Each word or pattern has a name. tests/test_verify_site.py holds one page for each name.
WORDS = {
    "additionally": r"(?:^|[.?!:][\"')\]]*\s+)\W*additionally\b", "align with": r"\b(?:align(?:s|ed|ing)?|in alignment)\s+with\b",
    "boasts": r"\bboast(?:s|ed|ing)?\b", "bolstered": r"\bbolster(?:s|ed|ing)?\b", "crucial": r"\bcrucial(?:ly)?\b",
    "deep dive": r"\bdeep[\s-]+div(?:e|es|ing)\b|\bdiv(?:e|es|ed|ing)\s+(?:deep(?:er)?|into)\b", "delve": r"\bdelv(?:e|es|ed|ing)\b",
    "emphasizing": r"\bemphasi[sz](?:e|es|ed|ing)\b", "enduring": r"\bendur(?:e|es|ed|ing)\b",
    "enhance": r"\benhanc(?:e|es|ed|ing|ements?)\b", "fostering": r"\bfoster(?:s|ed|ing)?\b",
    "garner": r"\bgarner(?:s|ed|ing)?\b", "highlight": r"(?<!yellow )\bhighlight(?:s|ed|ing)?\b", "interplay": r"\binterplay\b",
    "intricate": r"\bintrica(?:te|tely|cy|cies)\b", "key": r"\bkey\s+(?!(?:and|or|is|for|on|at|of|to)\b)\w|\b(?:is|are|was|were|be)\s+key\b",
    "landscape": r"\blandscapes?\b(?!\s+(?:maintenance|architects?|architecture|services?|contracts?|work|irrigation|supplies))",
    "meticulous": r"\bmeticulous(?:ly)?\b", "pivotal": r"\bpivotal\b", "robust": r"\brobust(?:ly|ness)?\b",
    "showcase": r"\bshowcas(?:e|es|ed|ing)\b", "tapestry": r"\btapestr(?:y|ies)\b", "testament": r"\btestaments?\b",
    "underscore": r"\bunderscor(?:e|es|ed|ing)\b", "valuable": r"\b(?:in)?valuabl[ey]\b", "vibrant": r"\bvibran(?:t|tly|cy)\b",
}
PATTERNS = {
    "inflated importance": r"\b(?:stands?|stood|serves?|served|standing|serving) as (?:an?|the)\b|\bplay(?:s|ed|ing)? an? (?:\w+ ){0,2}(?:role|part)\b"
                           r"|\breflect(?:s|ed|ing)? (?:an? |the )?(?:broader|wider|larger|growing)\b|\bmark(?:s|ed|ing)? an? (?:new|major|turning|milestone)\b"
                           r"|\b(?:vital(?! (?:records|statistics))|groundbreaking|significance|significant(?:ly)?|transformative|unprecedented|backbone"
                           r"|cornerstone|lifeblood|lifeline|more than ever|fast-paced|turning point|at the heart of|ever-(?:changing|evolving|growing))\b",
    "promotional tone": r"\b(?:breathtaking|stunning|seamless(?:ly)?|cutting[- ]edge|state[- ]of[- ]the[- ]art|world[- ]class"
                        r"|best[- ]in[- ]class|powerful|comprehensive(?! plan)|trusted|unparalleled|unrivaled|game[- ]chang\w+"
                        r"|revolutioni[sz]\w*|revolutionary|innovative|effortless(?:ly)?|ultimate|premier|renowned|exceptional|leading(?! zeros?)"
                        r"|supercharge\w*|unlock\w*|empower\w*|elevate\w*|streamline\w*|one[- ]stop|must[- ]have|amazing|exciting"
                        r"|hassle[- ]free|user[- ]friendly|easy[- ]to[- ]use|all[- ]in[- ]one|fingertips|go[- ]to|definitive|intuitive|sleek|lucrative"
                        r"|unbeatable|a wealth of|look no further|gone are the days|never miss|win more|bid smarter)\b|!",
    "negative parallelism": r"(?:\bnot|n't) (?:just|only|merely|simply)\b"
                            r"|(?:\bnot|n't) (?:an?|the|about|from|for) [^.?!;:]{1,80}[,;] ?(?:but (?:an?|about|from|for)|it's|it is|they are|rather)\b"
                            r"|n't an? [^.?!]{1,60}\. it's an?\b|(?:^|[.?!] )no [^.?!,]{1,40}[.,] no [^.?!]{1,40}(?:[.,]|$)|\bless \w+[.,;] more\b"
                            r"|\bmore than (?:just|a mere|an? (?!(?:day|week|month|year|dollar|hundred|thousand|million)\b))"
                            r"|(?:^|[.?!] )(\w+) \w+[.,] \1 \w+[.,] (?:and )?\1 \w+",
    "shallow analysis": r", (?:thereby |thus |while |further )?(?:highlighting|reflecting|showcasing|underscoring|emphasizing|making"
                        r"|allowing|enabling|helping|giving|providing|offering|demonstrating|showing|signaling|contributing|creating|driving"
                        r"|reinforcing|cementing|solidifying|building|keeping|bringing)\b|\bensuring\b|\bthereby\b",
    "vague attribution": r"\b(?:experts?|analysts?|observers?|critics|insiders?|sources|studies|research|(?<!staff )reports?) (?:have |has )?(?:long )?"
                         r"(?:say|says|said|suggests?|believes?|agrees?|argues?|notes?|shows?|shown|indicates?|considers?|estimates?|claims?)\b"
                         r"|\b(?:many|some|people) (?:\w+ )?(?:say|said|suggest|believe|agree|argue)\b|\bwidely (?:regarded|known|seen|considered|believed|recognized)\b"
                         r"|\bit is (?:commonly |widely |often )?(?:said|believed|known|thought|estimated)\b"
                         r"|\baccording to (?:industry |recent |some |many |several )?(?:experts?|sources|reports?|studies|research)\b",
    "chatbot voice": r"\bi hope this\b|\b(?:certainly|absolutely|sure|of course|great question)!|\bwould you like\b|(?:^|[.?!:] )here(?:'s| is| are)\b"
                     r"|\blet me know\b|\bfeel free\b|\bhappy to help\b|\bas an? (?:\ufffc(?:,| assistant| language)|language model)|\bdon't hesitate\b|(?:^|[.?!:] )in (?:conclusion|summary)\b"
                     r"|\bto summari[sz]e\b|\blet's\b|\bit(?:'s| is) (?:important|worth) (?:to note|noting)\b|(?<!part )\bi(?:'m| am| can| will|'ll|'ve| have)\b"
                     r"|\bwelcome to\b|\bgot you covered\b|\bin the right place\b|\bwhether you're\b|\bplease note\b",
    "advice to a bidder": r"\b(?:you|bidders?|contractors?) (?:should|ought to|can win|(?:must|need to) (?:bid|price|beat|act|watch|prepare))\b"
                          r"|\bwe (?:recommend|suggest|advise)\b|(?<!\ba )(?<!\bthe )(?<!\bsealed )\bbid (?:below|under|lower|less|higher|above|over)\b"
                          r"|\bundercut\w*\b|\b(?:over|under)(?:priced|paid|pays|bid)\b|\b(?:good|great|bad|better|best) (?:deal|price|opportunity|time to bid)\b"
                          r"|\bworth bidding\b|\bconsider bidding\b|\bnow is the time\b|\bbeat the incumbent\b|\beasy win\b|\bpays? too (?:much|little)\b"
                          r"|\blikely to (?:lose|win)\b|\bprice your bid\b",
    "dash as punctuation": r"[\u2012\u2013\u2014\u2015\u2212]|(?:^|\s)-{1,3}(?:\s|$)|\w--+\w",
    "a row of marks": r"[*|#=_~]{3,}",
}
NOT_ON_METHOD = {
    "process narration": r"\b(?:after|upon|having) (?:careful(?:ly)? |a |closer )?(?:reading|reviewing|reviewed|analy[sz](?:ing|ed)|analysis|examining|examined"
                         r"|checking|looking|inspection|review(?! by))\b|\bby (?:reviewing|analy[sz]ing|examining)\b|\bon (?:closer|review)\b"
                         r"|\b(?:we|i)(?:'ve| have| has)? (?:\w+ly )?(?:reviewed|analy[sz]ed|examined|looked|found|checked|searched|compiled|gathered|read|combed|scoured)\b"
                         r"|\bbased on (?:our|my|the|a) (?:review|analysis|research|findings|sources)\b|\b(?:our|my) (?:analysis|research|review|findings)\b",
}
# Words that prove nothing alone. Three different ones on a page are a cluster.
CLUSTER = ("notably", "moreover", "furthermore", "ensur(?:e|es|ed)", "leverag(?:e|es|ed|ing)", "navigat(?:e|es|ing)", "realms?", "journeys?",
           "ecosystems?", "insights?", "actionable", "tailored", "holistic", "dynamic", "diverse", "myriad", "plethora", "nuanced",
           "ultimately", "essential", "impactful", "curated", "unique", "strategic", "solutions?", "rich")
CLUSTER_MIN = 3

COMPILED = {name: re.compile(rule, re.I) for name, rule in {**WORDS, **PATTERNS, **NOT_ON_METHOD}.items()}
STYLE_SHEET = {
    "a gradient": r"gradient\s*\(", "a blur or filter": r"\b(?:backdrop-)?filter\s*:|\bblur\s*\(", "a shadow": r"\b(?:box|text)-shadow\s*:(?!\s*none)|drop-shadow",
    "motion": r"@keyframes|\banimation(?:-\w+)*\s*:(?!\s*none)|\btransition(?:-\w+)*\s*:(?!\s*none)|scroll-behavior\s*:\s*smooth",
    "italics": r"font-style\s*:\s*(?:italic|oblique)|\bfont\s*:[^;}]*\b(?:italic|oblique)\b", "title case": r"text-transform\s*:\s*capitalize",
    "a background image": r"background(?:-image)?\s*:[^;}]*url\s*\(", "a rounded card": r"\bborder-(?:\w+-\w+-)?radius\s*:(?!\s*0(?:px|r?em)?\s*[;}])",
}
HYPHENS = str.maketrans({"\u2019": "'", "\u2010": "-", "\u2011": "-", "\u00ad": None, "\u200b": None, "\u2060": None})


def is_emoji(char: str) -> bool:
    """Any sign past the Latin letters that is not a quote mark or a trade mark sign: emoji, stars, arrows, icon-font signs."""
    return ord(char) > 0x24F and char not in "\u2010\u2011\u2012\u2013\u2014\u2015\u2018\u2019\u201c\u201d\u2122\u2212" + QUOTE


def title_case(text: str, names: list[str]) -> str | None:
    """The first word of a heading that has a capital it should not have. names: proper names, any length."""
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", QUOTE, text)
    if len(re.findall(r"\b[A-Z]{4,}\b", text)) > 1:
        return text
    for sentence in re.split(r"(?<=[.?!:])\s+", text):
        for word in sentence.split()[1:]:
            bare = word.strip("\"'().,?!:;")
            if bare[:1].isupper() and not re.fullmatch(r"[A-Z][A-Z\W\d]+s?", bare):
                return bare
    return None


def lint(pieces: list[tuple[str, str]], names: list[str], bold: list[str], method_page: bool = False) -> list[str]:
    """Every break of the style rules in one page's copy.

    pieces: (kind, text) for each block of text, kind is "heading" or "text", with QUOTE where a record quote was.
    names: proper names, exempt wherever they stand. bold: what each bold element holds beside a record quote or a count."""
    out, pieces = [], list(dict.fromkeys(pieces))  # a table says "not stated" many times, and once is enough to read
    whole = "\n".join(text for _, text in pieces)
    named = re.compile("|".join(rf"(?<!\w){re.escape(name)}(?!\w)" for name in sorted(names, key=len, reverse=True)), re.I)
    copy = [named.sub(QUOTE, text.translate(HYPHENS)) for _, text in pieces]
    for name, rule in COMPILED.items():
        if name in NOT_ON_METHOD and method_page:
            continue
        found = next(filter(None, map(rule.search, copy)), None)
        if found:
            out.append(f"{name}: \"{found.group(0).strip()}\"")
    if any(is_emoji(char) for char in whole):
        out.append("emoji")
    if re.search("[\u2018\u2019\u201c\u201d]", whole) and re.search("['\"]", whole):
        out.append("curly and straight quotes mixed")
    found = [word for word in CLUSTER if re.search(rf"\b{word}\b", whole, re.I)]
    if len(found) >= CLUSTER_MIN:
        out.append("a cluster of stock words: " + ", ".join(found))
    for kind, text in pieces:
        word = title_case(text, names) if kind == "heading" else None
        if word:
            out.append(f"title case in a heading: \"{word}\"")
    if len(bold) > 1:
        out.append(f"{len(bold)} bold elements on one page")
    if any(bold):
        out.append("bold text that is not a figure")
    return out


def lint_style_sheet(css: str) -> list[str]:
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    return [f"the style sheet uses {name}" for name, rule in STYLE_SHEET.items() if re.search(rule, css, flags=re.I)]
