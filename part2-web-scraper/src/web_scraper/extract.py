"""Extract ordered content blocks from noisy or malformed HTML."""

from bs4 import BeautifulSoup, Comment, Declaration, Doctype, NavigableString, ProcessingInstruction, Tag

from .fetch import HtmlPage


class ExtractionError(ValueError):
    """The HTML contained no usable text."""


_NOISE = (
    "head, script, style, nav, header, footer, aside, form, noscript, template, iframe, svg, "
    "[hidden], [aria-hidden=true], [role=navigation], [role=banner], [role=complementary], "
    "[role=contentinfo], .ad, .ads, .advertisement, .cookie-banner, .newsletter, .sidebar"
)
_BLOCKS = {
    "article", "blockquote", "br", "div", "dl", "dt", "dd", "h1", "h2", "h3", "h4",
    "h5", "h6", "li", "main", "ol", "p", "pre", "section", "table", "td", "th", "tr", "ul",
}


def _blocks(root: Tag) -> list[str]:
    fragments: list[str] = []
    blocks: list[str] = []

    def flush() -> None:
        text = " ".join("".join(fragments).split())
        if text:
            blocks.append(text)
        fragments.clear()

    stack = [root]
    while stack:
        node = stack.pop()
        if node is None:
            flush()
        elif isinstance(node, NavigableString) and not isinstance(
            node, (Comment, Declaration, Doctype, ProcessingInstruction)
        ):
            fragments.append(str(node))
        elif isinstance(node, Tag):
            if node.name in _BLOCKS:
                flush()
                stack.append(None)
            stack.extend(reversed(node.contents))
    flush()
    return blocks


def extract_blocks(page: HtmlPage) -> list[str]:
    """Prefer the strongest semantic container, falling back to the cleaned body."""
    soup = BeautifulSoup(page.content, "html.parser", from_encoding=page.encoding)
    # Article-local headings are useful even when wrapped in a header.
    for header in soup.select("article header, main header, [role=main] header"):
        header.unwrap()
    for node in soup.select(_NOISE):
        if node.parent is not None:
            node.decompose()
    # Prefer an outer semantic container so sibling articles in a main region survive.
    candidates = soup.select("main, [role=main]") or soup.select("article")
    best = max((_blocks(node) for node in candidates), key=lambda blocks: sum(map(len, blocks)), default=[])
    result = best or _blocks(soup.body or soup)
    if not result:
        raise ExtractionError("No usable page content was found.")
    return result
