"""python -m ruru_doc_tools chunks|facts --help"""
import argparse
import json
import os
import sys
from pathlib import Path

from .chunks import chunks, markdown_chunks, pdf_lines, sections, split
from .llm import FACTS, Chat
from .quotes import verify


def main():
    p = argparse.ArgumentParser(prog="ruru-doc-tools", description=__doc__)
    s = p.add_subparsers(dest="do", required=True)
    for do, what in (("chunks", "cut a document at its headings"), ("facts", "facts a model finds, each with a checked quote")):
        a = s.add_parser(do, help=what)
        a.add_argument("file", type=Path, help=".pdf, .md or .txt")
        a.add_argument("--name", help="what people call it (default: the file's name)")
        a.add_argument("-o", "--out", type=Path, help="JSON Lines file (default: the screen); facts goes on where it stopped")
        if do == "chunks":
            a.add_argument("--limit", type=int, default=400, help="characters per chunk (default: %(default)s)")
        else:
            a.add_argument("--url", required=True, help="a server that speaks the OpenAI chat API, such as http://127.0.0.1:8080")
            a.add_argument("--model", default="")
            a.add_argument("--extra", type=json.loads, default={}, help="more JSON fields for each request")
    o = p.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    name, pdf = o.name or o.file.stem, o.file.suffix.lower() == ".pdf"
    pages = pdf_lines(o.file) if pdf else None
    if pdf and not any(pages):
        sys.exit(f"{o.file}: no text in this PDF (scanned pages?)")

    if o.do == "chunks":
        found = chunks(name, pages, o.limit) if pdf else [(1, c) for c in markdown_chunks(name, o.file.read_text("utf-8"), o.limit)]
        lines = "".join(json.dumps(dict(id=i, page=page, text=text), ensure_ascii=False) + "\n" for i, (page, text) in enumerate(found))
        o.out.write_text(lines, "utf-8") if o.out else sys.stdout.write(lines)
        return

    if pdf:
        work = [(page, ", ".join(x for x in (name, parent, h) if x), t) for page, parent, h, body in sections(pages) for t in split(body, 1200)]
    else:
        work = [(1, name, t) for t in split(o.file.read_text("utf-8"), 1200)]
    done = {json.loads(x)["id"] for x in o.out.read_text("utf-8").splitlines()} if o.out and o.out.exists() else set()
    # (an API key is read from the environment: a command line can be seen by other programs)
    chat = Chat(o.url, o.model, os.environ.get("LLM_API_KEY"), o.extra)
    for i, (page, head, text) in enumerate(work):
        if i in done or len(text) <= 40:
            continue
        kept, refused = verify(chat.text(f"{FACTS}\n\n{head}\n{text}", 1800), f"{head}\n{text}")
        line = json.dumps(dict(id=i, page=page, under=head, facts=kept, refused=refused), ensure_ascii=False)
        if o.out:
            with o.out.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        else:
            print(line, flush=True)


if __name__ == "__main__":
    main()
