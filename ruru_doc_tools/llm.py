"""Any server that speaks the OpenAI chat API: llama.cpp's llama-server, Ollama, vLLM, Garlic LLM on a PS4..."""
import json
import time
import urllib.error
import urllib.request

FACTS = ("Here is a part of a document. Write down the useful information in it as sentences that can be understood without the "
         "document: name the subject, give values with their units, and the condition if there is one. A table's row or a "
         "list's item becomes a sentence. Leave out page numbers and cross-references. At most twelve sentences, in the "
         "language of the document.\n"
         'Reply with a single JSON array: [{"fact": the sentence, "quote": the passage, copied word for word}, ...]. '
         "An empty array if there is nothing.")


class Chat:
    def __init__(self, url, model="", api_key=None, extra=None, tries=20):
        """url: with /v1 or without. extra: more fields for each request, such as
        {"chat_template_kwargs": {"enable_thinking": False}} for Qwen with llama-server."""
        self.url = url.rstrip("/").removesuffix("/v1") + "/v1/chat/completions"
        self.model, self.extra, self.tries = model, extra or {}, tries
        self.headers = {"Content-Type": "application/json"} | ({"Authorization": f"Bearer {api_key}"} if api_key else {})

    def __call__(self, prompt, max_tokens=400, **more):
        """-> the server's reply, with "seconds". Waits while the server is busy (503) or away."""
        body = dict(messages=[dict(role="user", content=prompt)], max_tokens=max_tokens, temperature=0) | self.extra | more
        if self.model:
            body["model"] = self.model
        request, last = urllib.request.Request(self.url, json.dumps(body).encode(), self.headers), None
        for i in range(self.tries):
            if i:
                time.sleep(10)
            t = time.time()
            try:
                with urllib.request.urlopen(request, timeout=1200) as r:
                    return json.load(r) | {"seconds": time.time() - t}
            except urllib.error.HTTPError as e:
                if e.code != 503:
                    raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf8', 'replace')[:500]}") from None
                last = e
            except OSError as e:
                last = e
        raise ConnectionError(f"{self.url}: {last}")

    def text(self, prompt, max_tokens=400, **more):
        return self(prompt, max_tokens, **more)["choices"][0]["message"].get("content") or ""
