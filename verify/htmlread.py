"""The verifier's own reading of a built page: a tree of elements, from the standard library's parser.

parse() also returns every way the page is not well formed. A browser repairs such a page by its own rules, so
what a reader sees could differ from what the checks read. Any problem here is a failure in check V8.
"""
from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser

VOID = {"meta", "link", "br", "wbr", "img", "input", "path", "rect"}  # path and rect close themselves inside an svg
INLINE_ONLY = {"p", "h1", "h2", "a", "span", "b", "caption", "label", "button"}
BLOCK = {"p", "h1", "h2", "ul", "ol", "li", "dl", "div", "section", "table", "form", "figure", "nav", "main", "header", "footer"}
SPACE = re.compile(r"[ \t\r\n\f]+")


class Node:
    def __init__(self, tag: str, attrs: dict[str, str | None], parent: "Node | None"):
        self.tag, self.attrs, self.parent = tag, attrs, parent
        self.children: list[Node | str] = []
        self._under: list[Node] | None = None

    def walk(self) -> list["Node"]:
        """This element and every element under it, in page order. Kept after the first call: a read page does not change."""
        if self._under is None:
            self._under = [self]
            for child in self.children:
                if isinstance(child, Node):
                    self._under += child.walk()
        return self._under

    def find(self, *tags: str, **attrs) -> list["Node"]:
        """Elements under this one with one of the tags and each attribute. Write data_q for data-q, cls for class.
        A value of True asks only that the attribute is there. cls matches one of the element's classes."""
        def fits(node: Node) -> bool:
            for name, want in attrs.items():
                if name == "cls":
                    if want not in (node.attrs.get("class") or "").split():
                        return False
                elif name.replace("_", "-") not in node.attrs or (
                        want is not True and node.attrs[name.replace("_", "-")] != want):
                    return False
            return True
        return [node for node in self.walk()[1:] if (not tags or node.tag in tags) and fits(node)]

    def under(self, *tags: str) -> "Node | None":
        """The nearest element around this one with one of the tags."""
        node = self.parent
        while node is not None and node.tag not in tags:
            node = node.parent
        return node

    def text(self, skip=lambda node: False) -> str:
        """The text as a reader sees it: a br is a line break, a wbr is nothing, and any other run of white space is one space."""
        parts: list[str] = []

        def add(node: Node) -> None:
            for child in node.children:
                if isinstance(child, str):
                    parts.append(SPACE.sub(" ", child))
                elif child.tag == "br":
                    parts.append("\n")
                elif not skip(child):
                    add(child)
        add(self)
        lines = "".join(parts).split("\n")
        return "\n".join(re.sub(" +", " ", line).strip(" ") for line in lines).strip("\n")


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#page", {}, None)
        self.at = self.root
        self.problems: list[str] = []
        self.declared = 0

    def handle_starttag(self, tag, attrs):
        names = [name for name, _ in attrs]
        if not self.get_starttag_text()[:len(tag) + 1].isascii():  # the parser takes the Kelvin sign for a k. A browser does not
            self.problems.append(f"<{tag}> is not spelled in plain letters")
        if len(set(names)) != len(names):
            self.problems.append(f"<{tag}> gives an attribute twice")
        if tag in ("path", "rect") and not self.get_starttag_text().rstrip().endswith("/>"):
            self.problems.append(f"<{tag}> is never closed")
        if self.at.tag in INLINE_ONLY and tag in BLOCK:
            self.problems.append(f"<{tag}> inside <{self.at.tag}>, which a browser moves out")
        node = Node(tag, dict(attrs), self.at)
        self.at.children.append(node)
        if tag not in VOID:
            self.at = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.problems.append(f"<{tag}/> does not close itself in HTML")
            self.at = self.at.parent

    def handle_endtag(self, tag):
        if self.at.tag != tag:
            self.problems.append(f"</{tag}> closes nothing here")
            return
        self.at = self.at.parent

    def handle_data(self, data):
        self.at.children.append(data)

    def handle_comment(self, data):
        self.problems.append("the page holds a comment")

    def handle_pi(self, data):
        self.problems.append("the page holds a processing instruction")

    def unknown_decl(self, data):
        self.problems.append("the page holds an unknown declaration")

    def handle_decl(self, decl):
        self.declared += 1
        if decl.lower() != "doctype html":
            self.problems.append("the document type is not html")


def parse(text: str) -> tuple[Node, list[str]]:
    reader = _Reader()
    reader.feed(text)
    reader.close()
    if any(not unescape(code) for code in re.findall("&#[xX]?[0-9a-fA-F]+;?", text)):  # the parser drops it and a browser keeps it
        reader.problems.append("the page holds the code of a sign that does not show")
    if reader.at is not reader.root:
        reader.problems.append(f"<{reader.at.tag}> is never closed")
    if reader.declared != 1 or not text.lower().startswith("<!doctype html>"):
        reader.problems.append("the page does not start with one document type")
    return reader.root, reader.problems
