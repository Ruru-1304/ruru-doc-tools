# ruru-doc-tools

Découper des documents à leurs titres, et vérifier ce qu'un modèle de langage en dit. [English](README.md)

Trois petits outils pour qui donne des documents à un moteur de recherche ou à un modèle local :

1. **Des morceaux qui savent d'où ils viennent.** Chacun commence par le nom du document et les titres sous lesquels il se trouve. Dans un PDF, les titres se reconnaissent à la taille et à la graisse des caractères. Aucun modèle nécessaire.
2. **Des citations vérifiées par du code.** Le modèle donne chaque fait avec le passage recopié ; un fait dont la citation n'est pas dans le texte, ou qui contient un nombre absent du texte, est refusé.
3. **Un petit banc d'essai en français** pour modèles locaux, dont le code sait vérifier les réponses.

Python 3.10 ou plus récent, aucune dépendance sauf `pypdfium2` pour les PDF.

## Installer

```
git clone https://github.com/Ruru-1304/ruru-doc-tools
cd ruru-doc-tools
pip install ".[pdf]"
```

## Morceaux

```
ruru-doc-tools chunks notice.pdf --name "Pompe à chaleur Ardenn 500" --limit 400 -o morceaux.jsonl
```

```json
{"id": 41, "page": 12, "text": "Pompe à chaleur Ardenn 500, Entretien, Filtre: Nettoyer le filtre tous les 3 mois, à l'eau froide seulement."}
```

Donner à `--name` les mots qu'on emploiera dans les questions, pas un nom de fichier. Depuis Python : `chunks(nom, pdf_lines(fichier), 400)`, ou `markdown_chunks(nom, texte, 400)` pour du texte ou du Markdown.

**Pourquoi cela aide.** Dans un assistant local doté d'un petit modèle de recherche, sur trois notices jamais vues et 48 questions écrites avant toute mesure, le texte montré à l'assistant contenait la réponse 21 fois sur 48 avec son import ordinaire, et 37 à 38 fois avec ceux-ci. Une partie du gain vient de la brièveté : cet assistant ne lisait que les 400 premiers caractères de chaque résultat. Mesurez avec vos propres documents.

## Faits avec citation vérifiée

Tout serveur qui parle l'API de discussion d'OpenAI convient : `llama-server` de llama.cpp, Ollama, vLLM, Garlic LLM…

```
ruru-doc-tools facts notice.pdf --name "Pompe à chaleur Ardenn 500" --url http://127.0.0.1:8080 -o faits.jsonl
```

Pour un modèle Qwen sur `llama-server`, ajouter `--extra '{"chat_template_kwargs": {"enable_thinking": false}}'`. Une clé d'API se lit dans la variable `LLM_API_KEY`. Le texte du document est envoyé au serveur indiqué, et à rien d'autre. Relancée avec le même `-o`, la commande reprend où elle s'était arrêtée ; pour un document modifié, choisir un nouveau fichier.

En Python, avec la réponse de n'importe quel modèle :

```python
from ruru_doc_tools import verify
gardes, refuses = verify('[{"fact": "Le bras mesure 62 cm", "quote": "Son bras mesure 62,5 centimètres"}]', texte)
```

`differing_numbers(a, b)` et `word_overlap(a, b)` comparent deux lectures d'une même page, par exemple celle d'un modèle et celle d'un OCR, et disent ce qu'une personne doit regarder.

## Le banc d'essai

```
python bench/french_bench.py --url http://127.0.0.1:8080 --out results/mon-modele.jsonl
```

Dossiers et énoncés inventés, température 0. Les épreuves sont décrites en tête du [programme](bench/french_bench.py). `fix` et `write` **exécutent le code écrit par le modèle** : elles sont désactivées sans `--run-code`, et se lancent plutôt dans une machine virtuelle ou un conteneur. `--check` contrôle le banc lui-même.

| Réponses justes | Qwen3.5-4B, Q4_K_M, RTX 2060 |
|---|---|
| `ledger` : le modèle calcule le solde | 0 sur 20 |
| `ledger-parts` : le modèle recopie les montants, le code calcule | 16 sur 20 |
| `contradiction` : oui ou non tout de suite | 17 sur 30 |
| `contradiction-reasoned` : une phrase de raisonnement d'abord | 27 sur 30 |
| `support` : l'extrait établit-il l'affirmation ? | 19 sur 20 |
| `fix` : corriger une fonction | 8 sur 10 |
| `write` : écrire une fonction | 3 sur 12 |

Ce que nous en retenons : **le modèle lit, le code calcule et vérifie.**

## Limites

- Une citation vérifiée prouve que les mots sont dans le texte. Elle ne prouve pas que le fait est bien compris, complet ou encore vrai.
- Un PDF numérisé n'a pas de texte : passer d'abord un OCR. La commande le signale.
- Un titre qui ne se distingue que par sa couleur ou son numéro n'est pas vu. Les tableaux sortent ligne par ligne. Un PDF en colonnes sort dans l'ordre du fichier.
- La détection des titres a été réglée sur deux notices en français et fonctionne sur trois autres. D'autres mises en page demanderont peut-être d'autres seuils (`sections` dans [chunks.py](ruru_doc_tools/chunks.py)).
- Le banc est petit et écrit par peu de mains : un écart de quelques réponses ne veut rien dire. Certaines paires de `contradiction` se discutent. `ledger-parts` et `contradiction-reasoned` ont été écrites après avoir vu échouer les versions simples, sur les mêmes questions. Une fois public, le banc a pu être vu par de futurs modèles.

## Tests

`python -m unittest discover tests`

Écrit avec l'aide d'un assistant d'IA (Claude).

## Licence

[MIT](LICENSE). `pypdfium2` (facultatif) est sous Apache-2.0 ou BSD-3-Clause, et PDFium sous BSD-3-Clause.
