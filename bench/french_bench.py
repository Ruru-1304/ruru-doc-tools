"""A small bench in French for a local model: answers that code can check, invented documents, temperature 0.

  python bench/french_bench.py --url http://127.0.0.1:8080 --out results/my-model.jsonl [--tasks ledger,support] [--run-code]

Goes on where it stopped: one line per question in --out. Tasks:
  ledger                   a file with revisions, a draft and a refusal -> exact JSON, balance worked out by the model
  ledger-think             the same, the model thinks first
  ledger-parts             the same, the model only copies the amounts and code works the balance out
  contradiction            two statements: can both be true? yes or no at once
  contradiction-reasoned   the same, with one sentence of reasoning before the verdict
  support                  does the extract establish the claim? (traps: plausible, but not in it)
  fix, write               functions to correct or to write, then RUN against tests: only with --run-code

--run-code runs what the model wrote, with your rights: a separate process and a time limit are not a sandbox. Use a
virtual machine or a container if you do not trust the model."""
import argparse
import json
import math
import random
import re
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from ruru_doc_tools.llm import Chat  # noqa: E402

DATA = json.loads((HERE / "data.json").read_text("utf-8"))
NEEDS_CODE = ("fix", "write")


def content(r):
    return r["choices"][0]["message"].get("content") or ""


def json_object(text):
    m = re.search(r"\{.*\}", text, re.S)
    try:
        o = json.loads(m[0]) if m else {}
        return o if isinstance(o, dict) else {}
    except ValueError:
        return {}


def yes_probability(r):
    """Of OUI against NON at the first token; the bare answer if the server gives no logprobs."""
    first = ((r["choices"][0].get("logprobs") or {}).get("content") or [None])[0]
    if not first:
        m = re.match(r"\W*(OUI|NON)\b", content(r).upper())
        return float(m[1] == "OUI") if m else None
    p = dict(OUI=0.0, NON=0.0)
    for t in first["top_logprobs"]:
        token = t["token"].strip().upper()
        for word in p:
            if token and word.startswith(token):      # (some models write OUI in two tokens: O, UI)
                p[word] += math.exp(t["logprob"])
    return p["OUI"] / sum(p.values()) if sum(p.values()) else None


def run_code(code, tests):
    """-> the error, or "" if every test passes"""
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "answer.py"
        f.write_text(code + "\n" + tests, "utf-8")
        try:
            r = subprocess.run([sys.executable, "-I", str(f)], capture_output=True, text=True, errors="replace", timeout=10, cwd=d)
        except subprocess.TimeoutExpired:
            return "too long"
        return (r.stderr[-200:] or "error") if r.returncode else ""


def ledgers(n=20):
    rnd, found = random.Random(7), []
    for i in range(n):
        amount, credit, draft, paid = rnd.randrange(400, 3000, 5), rnd.randrange(20, 200, 5), rnd.randrange(20, 200, 5), rnd.randrange(50, 300, 5)
        d1, d2 = rnd.randint(1, 14), rnd.randint(15, 28)
        supplier = rnd.choice(["Atelier Méridien", "Brume & Fils", "Nordelec", "Verrière Lacaze"])
        owner = rnd.choice(["Inès Vauclair", "Karim Delorme", "Lucie Hanotte"])
        noise = " ".join(rnd.sample(["Le parking sera refait au printemps.", "La machine à café est de nouveau en service.",
                                     "Le courrier du mois précédent a été classé.", "Un stagiaire arrive la semaine prochaine.",
                                     "Les badges seront renouvelés en juin."], 3))
        text = (f"Compte rendu du {d1} mars. Fournisseur : {supplier}. Facture F-{4100 + i} validée pour {amount} EUR, échéance le {d1} avril. {noise}\n"
                f"Le 12 mars, un avoir de {credit} EUR est accordé et enregistré. Un second avoir de {draft} EUR a été préparé en brouillon, puis refusé.\n"
                f"Règlement partiel reçu : {paid} EUR. Lors de la réunion du 14 mars, l'échéance est reportée au {d2} avril. "
                f"{rnd.choice(['Hugo Pernet', 'Mona Riva'])} avait proposé fin mai, sans accord. Le dossier passe de Paul Audry à {owner}.")
        found.append((text, dict(facture=f"F-{4100 + i}", fournisseur=supplier, solde=amount - credit - paid, echeance=f"{d2} avril", responsable=owner)))
    return found


def ledger(chat, think=False):
    for text, want in ledgers():
        def ask(text=text, want=want):
            r = chat("DOCUMENT :\n" + text + "\n\nExtrais l'état final du dossier. Réponds par un seul objet JSON : "
                     '{"facture": texte, "fournisseur": texte, "solde": nombre restant dû en EUR, "echeance": "J mois", "responsable": "Prénom Nom"}.',
                     4200 if think else 200, chat_template_kwargs=dict(enable_thinking=think))
            got = json_object(content(r))
            return r, all(got.get(k) == v for k, v in want.items())
        yield ask


def ledger_parts(chat):
    for text, want in ledgers():
        def ask(text=text, want=want):
            r = chat("DOCUMENT :\n" + text + "\n\nRelève les données du dossier, sans rien calculer. Réponds par un seul objet JSON : "
                     '{"facture": texte, "fournisseur": texte, "montant_initial": nombre, "avoirs_accordes": [nombres], "avoirs_refuses": [nombres], '
                     '"reglements_recus": [nombres], "echeance": "J mois" (celle en vigueur), "responsable": "Prénom Nom" (actuel)}.', 250)
            got = json_object(content(r))
            try:
                got["solde"] = got["montant_initial"] - sum(got["avoirs_accordes"]) - sum(got["reglements_recus"])
            except (KeyError, TypeError):
                pass
            return r, all(got.get(k) == v for k, v in want.items())
        yield ask


def yes_no(chat, question, want):
    r = chat(question + "\nRéponds uniquement OUI ou NON.", 3, logprobs=True, top_logprobs=20)
    p = yes_probability(r)
    return r, p is not None and (p > .5) == want


def contradiction(chat):
    for x in DATA["contradiction"]:
        yield lambda x=x: yes_no(chat, f"Énoncé A : {x['a']}\nÉnoncé B : {x['b']}\nCes deux énoncés sont-ils contradictoires, c'est-à-dire "
                                 "impossibles à tenir pour vrais ensemble ?", x["contradictory"])


def contradiction_reasoned(chat):
    for x in DATA["contradiction"]:
        def ask(x=x):
            r = chat(f"Énoncé A : {x['a']}\nÉnoncé B : {x['b']}\nSi A est vrai, B peut-il être vrai aussi, tel quel ? "
                     "Compare en une phrase ce que chacun affirme (qui, quoi, quand, combien), puis termine par une ligne « VERDICT : COMPATIBLES » ou « VERDICT : CONTRADICTOIRES ».", 160)
            v = re.findall(r"VERDICT\W+(COMPATIBLES|CONTRADICTOIRES)", content(r).upper())
            return r, bool(v) and (v[-1] == "CONTRADICTOIRES") == x["contradictory"]
        yield ask


def support(chat):
    for x in DATA["support"]["claims"]:
        yield lambda x=x: yes_no(chat, f"EXTRAIT : {DATA['support']['extract']}\nAFFIRMATION : {x['claim']}\n"
                                 "L'extrait seul permet-il d'établir que l'affirmation est vraie ?", x["supported"])


def code_task(chat, prompt, tests, max_tokens):
    r = chat(prompt, max_tokens)
    m = re.search(r"```(?:python)?\n(.*?)```", content(r), re.S)
    return r, not run_code(m[1] if m else content(r), tests)


def fix(chat):
    for x in DATA["fix"]:
        yield lambda x=x: code_task(chat, f"But de la fonction : {x['goal']}\n```python\n{x['code']}\n```\nCorrige tous ses défauts. "
                                    "Réponds uniquement par le code Python complet dans un bloc ```python.", x["tests"], 600)


def write(chat):
    for x in DATA["write"]:
        yield lambda x=x: code_task(chat, f"Écris en Python : {x['goal']}\nRéponds uniquement par le code complet dans un bloc ```python.", x["tests"], 1200)


TASKS = {"ledger": ledger, "ledger-think": lambda chat: ledger(chat, True), "ledger-parts": ledger_parts, "contradiction": contradiction,
         "contradiction-reasoned": contradiction_reasoned, "support": support, "fix": fix, "write": write}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url")
    p.add_argument("--model", default="")
    p.add_argument("--out", type=Path)
    p.add_argument("--tasks", default="", help="names separated by commas (default: all that are allowed)")
    p.add_argument("--run-code", action="store_true", help="allow fix and write, which run the model's code")
    p.add_argument("--check", action="store_true", help="only check the bench: run the reference solutions of `write`")
    o = p.parse_args()
    if o.check:
        for x in DATA["write"]:
            assert not run_code(x["solution"], x["tests"]), x["goal"][:40]
        assert all(run_code(x["code"], x["tests"]) for x in DATA["fix"]), "a function of `fix` has no defect"
        print(f"{len(DATA['write'])} reference solutions pass, {len(DATA['fix'])} functions to correct fail as they should")
        return
    if not o.url or not o.out:
        p.error("--url and --out are needed")
    tasks = o.tasks.split(",") if o.tasks else [t for t in TASKS if o.run_code or t not in NEEDS_CODE]
    for t in tasks:
        if t not in TASKS:
            p.error(f"unknown task: {t}")
        if t in NEEDS_CODE and not o.run_code:
            p.error(f"{t} runs code written by the model: add --run-code if you accept that")
    chat = Chat(o.url, o.model, extra=dict(chat_template_kwargs=dict(enable_thinking=False)))
    o.out.parent.mkdir(parents=True, exist_ok=True)
    results = [json.loads(x) for x in o.out.read_text("utf-8").splitlines()] if o.out.exists() else []
    done = {(r["task"], r["n"]) for r in results}
    for t in tasks:
        for n, ask in enumerate(TASKS[t](chat)):
            if (t, n) in done:
                continue
            r, right = ask()
            results.append(dict(task=t, n=n, right=right, seconds=round(r["seconds"], 2), reply=content(r)))
            with o.out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(results[-1], ensure_ascii=False) + "\n")
        mine = [r for r in results if r["task"] == t]
        print(f"{t:24} {sum(r['right'] for r in mine):3}/{len(mine)}  median {statistics.median(r['seconds'] for r in mine):.1f} s", flush=True)


if __name__ == "__main__":
    main()
