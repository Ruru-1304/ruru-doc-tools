# ruru-doc-tools

Cut documents at their headings, and check what a language model says about them. [Français](README.fr.md)

Three small tools for anyone who feeds documents to a search engine or to a local model:

1. **Chunks that know where they come from.** Each piece starts with the document's name and the headings it is under. In a PDF, headings are found by the size and weight of the characters. No model needed.
2. **Quotes that code verifies.** The model gives each fact with the passage it copied; a fact whose quote is not in the text, or that contains a number the text does not, is refused.
3. **A small bench in French** for local models, with answers that code can check.

Python 3.10 or later, no dependency except `pypdfium2` for PDF files.

## Install

```
git clone https://github.com/Ruru-1304/ruru-doc-tools
cd ruru-doc-tools
pip install ".[pdf]"
```

## Chunks

```
ruru-doc-tools chunks manual.pdf --name "Ardenn 500 heat pump" --limit 400 -o chunks.jsonl
```

```json
{"id": 41, "page": 12, "text": "Ardenn 500 heat pump, Care, Filter: Clean the filter every 3 months, with cold water only."}
```

Use as `--name` the words people will ask with, not a file name. From Python: `chunks(name, pdf_lines(file), 400)`, or `markdown_chunks(name, text, 400)` for text and Markdown.

**Why it helps.** In a local assistant with a small embedding model, on three manuals never seen before and 48 questions written before measuring, the text shown to the assistant contained the answer 21 times of 48 with its ordinary import, and 37 to 38 times with these. Part of the gain comes from short chunks: that assistant read only the first 400 characters of each result. Measure with your own documents.

## Facts with a verified quote

Any server that speaks the OpenAI chat API works: llama.cpp's `llama-server`, Ollama, vLLM, Garlic LLM...

```
ruru-doc-tools facts manual.pdf --name "Ardenn 500 heat pump" --url http://127.0.0.1:8080 -o facts.jsonl
```

For a Qwen model on `llama-server`, add `--extra '{"chat_template_kwargs": {"enable_thinking": false}}'`. An API key is read from the variable `LLM_API_KEY`. The text of the document is sent to the server you name, and to nothing else. Started again with the same `-o`, it goes on where it stopped; for a changed document, choose a new file.

In Python, with any model's reply:

```python
from ruru_doc_tools import verify
kept, refused = verify('[{"fact": "The arm is 62 cm long", "quote": "Its arm is 62.5 centimetres"}]', text)
```

`differing_numbers(a, b)` and `word_overlap(a, b)` compare two readings of one page, such as a model's and an OCR program's, and say what a person should look at.

## The bench

```
python bench/french_bench.py --url http://127.0.0.1:8080 --out results/my-model.jsonl
```

Invented files and statements, temperature 0. The tasks are described at the top of [the program](bench/french_bench.py). `fix` and `write` **run the code that the model wrote**: they are off unless you add `--run-code`, and belong in a virtual machine or a container. `--check` tests the bench itself.

| Right answers | Qwen3.5-4B, Q4_K_M, RTX 2060 |
|---|---|
| `ledger`: the model works out the balance | 0 of 20 |
| `ledger-parts`: the model copies the amounts, code works it out | 16 of 20 |
| `contradiction`: yes or no at once | 17 of 30 |
| `contradiction-reasoned`: one sentence of reasoning first | 27 of 30 |
| `support` | 19 of 20 |
| `fix` | 8 of 10 |
| `write` | 3 of 12 |

What we take from it: **let the model read, and let code compute and verify.**

## Limits

- A verified quote proves that the words are in the text. It does not prove that the fact is well understood, complete or still true.
- A scanned PDF has no text: run an OCR first. The command says so.
- Headings that differ from the text only by colour or by a numbering are not seen. Tables come out line by line. PDF files with several columns come in the file's own order.
- The headings were tuned on two French manuals and read correctly in three others. Other layouts may need other thresholds (`sections` in [chunks.py](ruru_doc_tools/chunks.py)).
- The bench is small and written by few hands: a difference of a few answers means nothing. Some pairs of `contradiction` can be argued about. `ledger-parts` and `contradiction-reasoned` were written after seeing the failures of the plain versions, on the same questions. Now that it is public, future models may have seen it.

## Tests

`python -m unittest discover tests`

Written with the help of an AI assistant (Claude).

## Licence

[MIT](LICENSE). `pypdfium2` (optional) is Apache-2.0 or BSD-3-Clause, and PDFium BSD-3-Clause.
