"""Cut a document at its headings, and start every chunk with the document's name and the headings it is under.

In a PDF, headings are recognised by the size and weight of their characters. Plain code: no model."""
import collections
import re

HYPHENS = re.compile("[\x02\xad\ufffe]")       # what PDF readers give for a word cut at the end of a line
JOINED = re.compile("[\x02\xad\ufffe]\n")
LETTERS = re.compile(r"[^\W\d_]")
NUMBERING = re.compile(r"^\d+(\.\s?\d+)*\.?\s+")
BOLD = 600


def split(text, limit):
    """Pieces of at most `limit` characters, cut at sentences and lines, else at spaces, else anywhere."""
    if limit < 1:
        raise ValueError("limit must be at least 1")
    pieces = [""]
    for part in re.split(r"(?<=[.!?;:])\s+|\n+", text):
        part = " ".join(part.split())
        while part:
            cut = len(part) if len(part) <= limit else part.rfind(" ", 0, limit) + 1 or limit
            piece, part = part[:cut].strip(), part[cut:]
            if len(pieces[-1]) + len(piece) + 1 > limit:
                pieces.append("")
            pieces[-1] = (pieces[-1] + " " + piece).strip()
    return [p for p in pieces if p]


def pdf_lines(file):
    """PDF -> per page, [(line, size in points, weight)]. Needs pypdfium2. A scanned page has no lines: read it first."""
    import ctypes

    import pypdfium2
    import pypdfium2.raw as pdfium
    pages, most = [], lambda c: c.most_common(1)[0][0] if c else 0
    with pypdfium2.PdfDocument(file) as document:
        for page in document:
            text = page.get_textpage()
            lines, line, sizes, weights = [], "", collections.Counter(), collections.Counter()
            for i in range(text.count_chars() + 1):
                c = chr(pdfium.FPDFText_GetUnicode(text, i)) if i < text.count_chars() else "\n"
                if c in "\r\n":
                    if line.strip():
                        lines.append((line.strip(), most(sizes), most(weights)))
                    if c == "\n" or line:
                        line, sizes, weights = "", collections.Counter(), collections.Counter()
                    continue
                line += c
                if c.strip():
                    m = pdfium.FS_MATRIX()
                    pdfium.FPDFText_GetMatrix(text, i, ctypes.byref(m))
                    size = pdfium.FPDFText_GetFontSize(text, i) * (m.b ** 2 + m.d ** 2) ** .5
                    sizes[round(size * 2) / 2] += 1
                    weights[pdfium.FPDFText_GetFontWeight(text, i)] += 1
            pages.append(lines)
    return pages


def sections(pages):
    """[[(line, size, weight)] per page] -> [(page, parent heading, heading, text)]. Running headers and footers, and the
    dotted lines of a table of contents, are left out."""
    sizes, seen, unnumbered = collections.Counter(), collections.Counter(), lambda t: re.sub(r"\d+", "#", t)
    for page in pages:
        for line, size, _ in page:
            sizes[size] += len(line)
        seen.update({unnumbered(line) for line, _, _ in page})
    if not sizes:
        return []
    body = sizes.most_common(1)[0][0]
    running = {t for t, n in seen.items() if n > max(3, len(pages) / 5) and len(t) > 3}
    stands_out = lambda size, weight: size >= body + 1.5 or (weight >= BOLD and size >= body + .5)
    found, stack, current = [], [], []

    def close():
        if current:
            text = JOINED.sub("", "\n".join(t for _, t in current))
            found.append((current[0][0], stack[-2][1] if len(stack) > 1 else "", stack[-1][1] if stack else "", text))
            current.clear()

    for number, page in enumerate(pages, 1):
        page = [(HYPHENS.sub("", t[:-1]) + t[-1:], size, weight) for t, size, weight in page]
        page = [x for x in page if unnumbered(x[0]) not in running and not re.search(r"\.{5}|(\. ){5}", x[0])]
        i = 0
        while i < len(page):
            _, size, weight = page[i]
            heading, j = stands_out(size, weight), i + 1
            while heading and j < len(page) and page[j][1:] == (size, weight) and not re.match(r"\d+(\.\d+)*\.?\s", page[j][0]):
                j += 1                                                  # a heading on several lines
            title = " ".join(t for t, _, _ in page[i:j])
            if heading and len(title) <= 100 and len(LETTERS.findall(title)) >= 4:
                close()
                rank = size + (weight >= BOLD) * .1
                stack[:] = [s for s in stack if s[0] > rank]
                stack.append((rank, NUMBERING.sub("", title).strip(" :")[:70]))
            else:
                current.extend((number, t) for t, _, _ in page[i:j])
            i = j
    close()
    return found


def _under(names, text, limit):
    head = ", ".join(n for n in names if n)[:limit // 2] + ": "
    return [head + piece for piece in split(text, limit - len(head))]


def chunks(name, pages, limit=400):
    """-> [(page, chunk)] of at most `limit` characters. `name`: what people call the thing ("Ardenn 500 heat pump"),
    not a file name: it is what a question will contain."""
    if limit < 40:
        raise ValueError("limit must be at least 40")
    return [(page, c) for page, parent, heading, text in sections(pages)
            for c in _under((name, parent, heading), re.sub(r"-\n", "", text), limit)]


def markdown_chunks(name, text, limit=400):
    """The same for plain text or Markdown: "3. Care" or "## Care", alone on a line, is a heading."""
    if limit < 40:
        raise ValueError("limit must be at least 40")
    parts = re.split(r"^((?:\d+\. |#+ ).{1,80}(?<![.;:,\s]))[ \t]*$", text, flags=re.M)
    return [c for heading, body in [("", parts[0]), *zip(parts[1::2], parts[2::2])]
            for c in _under((name, heading.split(" ", 1)[-1].strip()), body, limit)]
