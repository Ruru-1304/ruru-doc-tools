"""python -m unittest discover tests"""
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from ruru_doc_tools import chunks, differing_numbers, is_quoted, markdown_chunks, numbers, sections, split, verify, word_overlap

BODY = [("Ordinary body text, long enough to count.", 9, 400)] * 3
ROOT = Path(__file__).resolve().parent.parent


class Chunks(unittest.TestCase):
    def test_split(self):
        self.assertEqual(split("One. Two. Three.", 10), ["One. Two.", "Three."])
        self.assertTrue(all(len(x) <= 10 for x in split("word " * 9 + "x" * 25, 10)))
        self.assertEqual("".join(split("x" * 25, 10)), "x" * 25)
        with self.assertRaises(ValueError):
            split("x", 0)

    def test_headings(self):
        page = [("1 Care", 14, 700), *BODY, ("1.1 Filter", 11, 700), *BODY, ("2 Faults", 14, 700), *BODY]
        self.assertEqual([s[1:3] for s in sections([page])], [("", "Care"), ("Care", "Filter"), ("", "Faults")])
        self.assertTrue(all(c.startswith("Pump, Care") for _, c in chunks("Pump", [page])[:2]))

    def test_running_header_and_contents_are_left_out(self):
        pages = [[(f"Ardenn 500 - page {i}", 9, 400), (f"Text of the page number {'abcdefgh'[i]}.", 9, 400)] for i in range(8)]
        pages[0].append(("Care . . . . . . . . 12", 9, 400))
        text = " ".join(s[3] for s in sections(pages))
        self.assertNotIn("Ardenn", text)
        self.assertNotIn(". . .", text)
        self.assertIn("number h", text)

    def test_empty_and_long_name(self):
        self.assertEqual(sections([[], []]), [])
        self.assertTrue(all(len(c) <= 60 for _, c in chunks("N" * 300, [BODY], 60)))
        self.assertTrue(all(len(c) <= 60 for c in markdown_chunks("N" * 300, "Some words. " * 30, 60)))

    def test_markdown(self):
        self.assertEqual(markdown_chunks("X", "One.\n1. Fitting\nTwo.\n## Care\nThree.\n2. Turn the power off."),
                         ["X: One.", "X, Fitting: Two.", "X, Care: Three. 2. Turn the power off."])


class Quotes(unittest.TestCase):
    def test_is_quoted(self):
        self.assertTrue(is_quoted("E04 ... See X", "| E04 | Fault | See X |"))
        self.assertTrue(is_quoted("It sleeps.", "It sleeps, they say"))
        for quote, text in (("...", "a"), ("", "a"), ("X ... E04", "E04 X"), ("made up", "a")):
            self.assertFalse(is_quoted(quote, text))

    def test_verify(self):
        text = "Its arm is 62.5 centimetres long and weighs 1 240 grams."
        reply = json.dumps([dict(fact="The arm is 62,5 cm long", quote="Its arm is 62.5 centimetres"),
                            dict(fact="It is 63 cm long", quote="Its arm is 62.5 centimetres"),
                            dict(fact="It is red", quote="Its red arm"), dict(fact=3, quote="arm"), "arm"])
        kept, refused = verify("Here:\n" + reply, text)
        self.assertEqual((len(kept), len(refused)), (1, 4))
        self.assertEqual(verify("[not JSON]", text), ([], []))
        self.assertEqual(verify("nothing", text), ([], []))

    def test_numbers(self):
        self.assertEqual(differing_numbers("14 March, 18 640 euros", "14 March 18640 euros"), [])
        self.assertEqual(differing_numbers("code 4417", "code 4411"), ["4411", "4417"])
        self.assertEqual(numbers("62,5 then 62.5"), {"62.5": 2})

    def test_word_overlap(self):
        self.assertEqual(word_overlap("the normal pressure", "normal pressure the"), 1)
        self.assertEqual(word_overlap("Life is beautiful", "Close the valve before any work"), 0)


class Model(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        reply = json.dumps([dict(fact="The filter is cleaned every 3 months", quote="Clean the filter every 3 months"),
                            dict(fact="The filter costs 20 euros", quote="Clean the filter")])
        data = json.dumps(dict(choices=[dict(message=dict(content=reply))])).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


class CommandLine(unittest.TestCase):
    def test_facts(self):
        server = HTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as t:
            doc, out = Path(t) / "pump.md", Path(t) / "facts.jsonl"
            doc.write_text("## Care\nClean the filter every 3 months, with cold water only.", "utf-8")
            for _ in range(2):       # the second time, everything is done already
                subprocess.run([sys.executable, "-m", "ruru_doc_tools", "facts", str(doc), "--url", f"http://127.0.0.1:{server.server_port}/v1",
                                "-o", str(out)], check=True, cwd=ROOT)
            lines = [json.loads(x) for x in out.read_text("utf-8").splitlines()]
        server.shutdown()
        server.server_close()
        self.assertEqual([(len(x["facts"]), len(x["refused"])) for x in lines], [(1, 1)])


if __name__ == "__main__":
    unittest.main()
