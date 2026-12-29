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
    "additionally": r"(?:^|[.?!:]\s+)additionally\b", "align with": r"\balign(?:s|ed|ing)?\s+with\b",
    "boasts": r"\bboast(?:s|ed|ing)?\b", "bolstered": r"\bbolster(?:s|ed|ing)?\b", "crucial": r"\bcrucial(?:ly)?\b",
    "deep dive": r"\bdeep[\s-]+div(?:e|es|ing)\b", "delve": r"\bdelv(?:e|es|ed|ing)\b",
    "emphasizing": r"\bemphasi[sz](?:e|es|ed|ing)\b", "enduring": r"\bendur(?:e|es|ed|ing)\b",
    "enhance": r"\benhanc(?:e|es|ed|ing|ements?)\b", "fostering": r"\bfoster(?:s|ed|ing)?\b",
    "garner": r"\bgarner(?:s|ed|ing)?\b", "highlight": r"\bhighlight(?:s|ed|ing)?\b", "interplay": r"\binterplay\b",
    "intricate": r"\bintrica(?:te|tely|cy|cies)\b", "key": r"\bkey\b", "landscape": r"\blandscapes?\b",
    "meticulous": r"\bmeticulous(?:ly)?\b", "pivotal": r"\bpivotal\b", "robust": r"\brobust(?:ly|ness)?\b",
    "showcase": r"\bshowcas(?:e|es|ed|ing)\b", "tapestry": r"\btapestr(?:y|ies)\b", "testament": r"\btestaments?\b",
    "underscore": r"\bunderscor(?:e|es|ed|ing)\b", "valuable": r"\bvaluable\b", "vibrant": r"\bvibrant(?:ly)?\b",
}
PATTERNS = {
    "inflated importance": r"\b(?:stands?|serves?|acts?|standing|serving) as (?:an?|the)\b|\bplays? an? (?:\w+ )?(?:role|part)\b"
                           r"|\breflects? (?:an?|the) (?:broader|wider|larger|growing)\b|\bmark(?:s|ed|ing)? an? (?:new|major|turning|milestone)\b"
                           r"|\b(?:vital|groundbreaking|landmark|significance|significant(?:ly)?|transformative|unprecedented)\b",
    "promotional tone": r"\b(?:breathtaking|stunning|seamless(?:ly)?|cutting[- ]edge|state[- ]of[- ]the[- ]art|world[- ]class"
                        r"|best[- ]in[- ]class|powerful|comprehensive|trusted|unparalleled|unrivaled|unmatched|game[- ]chang\w+"
                        r"|revolutioni[sz]\w*|revolutionary|innovative|effortless(?:ly)?|ultimate|premier|renowned|exceptional|leading"
                        r"|supercharge\w*|unlock\w*|empower\w*|elevate\w*|streamline\w*|one[- ]stop|must[- ]have|amazing|exciting)\b",
    "negative parallelism": r"\bnot (?:just|only|merely|simply)\b|\b(?:not|isn't|aren't|doesn't|don't) [^.?!;:]{1,80}[,;] ?(?:but|it's|it is|they are|rather)\b"
                            r"|\bno [^.?!]{1,40}[.,] no [^.?!]{1,40}[.,]|\bless \w+[,;] more\b|\bmore than (?:just|a mere)\b",
    "shallow analysis": r", (?:thereby |thus |while |further )?(?:highlighting|ensuring|reflecting|showcasing|underscoring|emphasizing|making"
                        r"|allowing|enabling|helping|giving|providing|offering|demonstrating|showing|signaling|contributing|creating|driving)\b",
    "vague attribution": r"\b(?:experts?|analysts?|observers?|critics|insiders?|sources|studies|research|reports?|many|some|people) "
                         r"(?:say|says|said|suggests?|believes?|agrees?|argues?|notes?|shows?|indicates?|considers?|estimates?|claims?)\b"
                         r"|\bis widely \w+\b|\bit is (?:said|believed|known|thought|estimated)\b|\baccording to (?:experts?|sources|reports?|studies|research)\b",
    "chatbot voice": r"\bi hope this\b|\b(?:certainly|absolutely|sure|of course|great question)!|\bwould you like\b|\bhere(?:'s| is| are) (?:an?|the|some|your|what|how)\b"
                     r"|\blet me know\b|\bfeel free\b|\bhappy to help\b|\bas an ai\b|\bdon't hesitate\b|\bin (?:conclusion|summary)\b|\bto summari[sz]e\b"
                     r"|\blet's\b|\bit's worth noting\b|\bit is (?:important|worth) (?:to note|noting)\b|\bi(?:'m| am| can| will|'ll|'ve| have)\b",
    "advice to a bidder": r"\b(?:you|bidders?|contractors?) (?:should|must|need to|ought to|can win)\b|\bwe (?:recommend|suggest|advise)\b"
                          r"|\bbid (?:below|under|lower|less|higher|above|over)\b|\bundercut\w*\b|\b(?:over|under)(?:priced|paid|pays|bid)\b"
                          r"|\b(?:good|great|bad|better|best) (?:deal|value|price|opportunity|time to bid)\b|\bworth bidding\b",
    "dash as punctuation": r"[\u2012\u2013\u2014\u2015\u2212]|(?:^|\s)-{1,3}(?:\s|$)|\w--+\w",
}
NOT_ON_METHOD = {
    "process narration": r"\b(?:after|upon|by|on) (?:reviewing|analy[sz]ing|examining|checking|looking|closer|review)\b"
                         r"|\b(?:we|i) (?:have |has )?(?:reviewed|analy[sz]ed|examined|looked|found|checked|searched|compiled|gathered|read)\b"
                         r"|\bbased on (?:our|my|the|a) (?:review|analysis|research|findings|sources)\b|\b(?:our|my) (?:analysis|research|review|findings)\b",
}
# Words that prove nothing alone. Three different ones on a page are a cluster.
CLUSTER = ("notably", "moreover", "furthermore", "overall", "ensure", "ensures", "leverage", "leverages", "navigate", "realm", "journey",
           "ecosystem", "insights", "actionable", "tailored", "holistic", "dynamic", "diverse", "myriad", "plethora", "nuanced",
           "ultimately", "essential", "impactful", "curated", "unique", "ongoing", "strategic", "solution", "solutions", "rich")
CLUSTER_MIN = 3

COMPILED = {name: re.compile(rule, re.I) for name, rule in {**WORDS, **PATTERNS, **NOT_ON_METHOD}.items()}
STYLE_SHEET = {
    "a gradient": r"gradient\s*\(", "a blur or filter": r"\b(?:backdrop-)?filter\s*:|\bblur\s*\(", "a shadow": r"\b(?:box|text)-shadow\s*:|drop-shadow",
    "motion": r"@keyframes|\banimation(?:-\w+)*\s*:|\btransition(?:-\w+)*\s*:", "italics": r"font-style\s*:\s*(?:italic|oblique)|\bfont\s*:\s*italic",
    "a background image": r"background(?:-image)?\s*:[^;}]*url\s*\(", "a rounded card": r"border-radius\s*:(?!\s*0\s*[;}])",
}


def is_emoji(char: str) -> bool:
    return ord(char) >= 0x1F000 or char in "\u200d\ufe0f\u20e3" or (unicodedata.category(char) == "So" and char != QUOTE)


def title_case(text: str, names: list[str]) -> str | None:
    """The first word of a heading that has a capital it should not have. names: proper names, any length."""
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", QUOTE, text)
    for sentence in re.split(r"(?<=[.?!:])\s+", text):
        for word in sentence.split()[1:]:
            bare = word.strip("\"'().,?!:;")
            if bare[:1].isupper() and not (bare.isupper() and len(bare) > 1):
                return bare
    return None


def lint(pieces: list[tuple[str, str]], names: list[str], bold: list[str], method_page: bool = False) -> list[str]:
    """Every break of the style rules in one page's copy.

    pieces: (kind, text) for each block of text, kind is "heading" or "text", with QUOTE where a record quote was.
    names: proper names a heading may hold. bold: the text of each bold element, quotes kept."""
    out = []
    whole = "\n".join(text for _, text in pieces)
    for name, rule in COMPILED.items():
        if name in NOT_ON_METHOD and method_page:
            continue
        for _, text in pieces:
            found = rule.search(text.replace("\u2019", "'"))
            if found:
                out.append(f"{name}: \"{found.group(0).strip()}\"")
                break
    if any(is_emoji(char) for char in whole):
        out.append("emoji")
    if re.search("[\u2018\u2019\u201c\u201d]", whole) and re.search("['\"]", whole):
        out.append("curly and straight quotes mixed")
    found = sorted({word for word in re.findall(r"[a-z]+", whole.lower()) if word in CLUSTER})
    if len(found) >= CLUSTER_MIN:
        out.append("a cluster of stock words: " + ", ".join(found))
    for kind, text in pieces:
        word = title_case(text, names) if kind == "heading" else None
        if word:
            out.append(f"title case in a heading: \"{word}\"")
    if len(bold) > 1:
        out.append(f"{len(bold)} bold elements on one page")
    if any(not re.search(r"\d", text) for text in bold):
        out.append("bold text that is not a figure")
    return out


def lint_style_sheet(css: str) -> list[str]:
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    return [f"the style sheet uses {name}" for name, rule in STYLE_SHEET.items() if re.search(rule, css, flags=re.I)]
