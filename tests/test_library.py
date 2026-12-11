"""De catalogus van taalmodellen uit ollama.com: uitlezen, pagina's volgen, cachen. Geen netwerk nodig.

Draaien: python -m unittest tests.test_library
"""

import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from app.util.inference import ollama


def entry(name, sizes=(), cloud=False):
    """Eén zoekresultaat zoals ollama.com het geeft (ingekort, opmaak van 2026-12-01)."""
    tags = '<span class="inline-flex items-center rounded-md bg-cyan-50 px-2 text-cyan-600">cloud</span>' if cloud else ""
    tags += "".join(f'<span class="inline-flex items-center rounded-md bg-[#ddf4ff] px-2 py-0.5 text-xs">{s}</span>' for s in sizes)
    return (f'<li><a href="/library/{name}" class="group grid"><h2 title="{name}"><span>{name}</span></h2>'
            f'<span class="bg-indigo-50 text-indigo-600">vision</span><span class="bg-indigo-50 text-indigo-600">tools</span>'
            f'<span title="79,684 downloads"><span>79.7K</span></span>{tags}</a></li>')


PAGE_1 = entry("qwen3-vl", ["2b", "4b"]) + entry("kimi-k3", cloud=True) + entry("glm-ocr")
PAGE_2 = entry("gemma4", ["e4b"]) + entry("qwen3-vl", ["2b"])


class LibraryTest(unittest.TestCase):
    def setUp(self):
        ollama._library = (0.0, [])

    def test_parse_maat_tags_cloud_overslaan_en_kale_naam(self):
        self.assertEqual(ollama._parse_library(PAGE_1), ["qwen3-vl:2b", "qwen3-vl:4b", "glm-ocr"])
        self.assertEqual(ollama._parse_library("<html>niets</html>"), [])

    def test_volgt_paginas_tot_een_lege_en_cachet(self):
        pages = {1: PAGE_1, 2: PAGE_2, 3: "<ul></ul>"}
        urls = []

        async def get(url, headers, timeout):
            urls.append(url)
            assert headers == {"HX-Request": "true"}  # zonder stuurt ollama.com terug naar pagina 1
            return httpx.Response(200, text=pages[int(url.rsplit("=", 1)[1])], request=httpx.Request("GET", url))

        with patch.object(ollama.client, "get", get):
            names = asyncio.run(ollama.library())
            again = asyncio.run(ollama.library())
        self.assertEqual(names, ["qwen3-vl:2b", "qwen3-vl:4b", "glm-ocr", "gemma4:e4b"])  # geen dubbelen
        self.assertEqual(again, names)
        self.assertEqual(len(urls), 3)  # de tweede keer uit de cache

    def test_ollama_com_weg_dan_de_vorige_lijst(self):
        ollama._library = (-10**9, ["qwen3-vl:4b"])  # verlopen
        with patch.object(ollama.client, "get", AsyncMock(side_effect=httpx.ConnectError("weg"))):
            self.assertEqual(asyncio.run(ollama.library()), ["qwen3-vl:4b"])


def registry(responses):
    """Nep client.get: url -> (status, body). Manifest-body = lijst laaggroottes. Houdt bij welke urls gevraagd zijn."""
    asked = []

    async def get(url, headers=None, follow_redirects=False, timeout=None):
        asked.append(url)
        status, body = responses.get(url, (404, "manifest unknown"))
        if isinstance(body, list):
            return httpx.Response(status, json={"layers": [{"size": s} for s in body]})
        return httpx.Response(status, text=body)
    return get, asked


OLLAMA = "https://registry.ollama.ai/v2/library/"
HF = "https://hf.co/v2/unsloth/Qwen3-VL-8B-Instruct-GGUF/manifests/"
BADGE = '<span class="bg-indigo-50 text-indigo-600">{}</span>'


class LookupTest(unittest.TestCase):
    def setUp(self):
        ollama._library = (10**12, ["qwen3-vl:4b", "qwen3-vl:8b"])  # catalogus vers in de cache

    def lookup(self, name, responses):
        get, self.asked = registry(responses)
        with patch.object(ollama.client, "get", get):
            return asyncio.run(ollama.lookup(name))

    def test_ollama_gevonden_met_labels_van_ollama_com(self):
        r = self.lookup("qwen3-vl:8b-instruct", {OLLAMA + "qwen3-vl/manifests/8b-instruct": (200, [5, 1]),
                                                 "https://ollama.com/library/qwen3-vl": (200, BADGE.format("vision") + BADGE.format("tools"))})
        self.assertEqual(r, {"source": "ollama", "name": "qwen3-vl:8b-instruct", "url": "https://ollama.com/library/qwen3-vl",
                             "found": True, "size": 6, "vision": True, "tools": True})

    def test_ollama_ongeschikt(self):
        r = self.lookup("llama3.2:3b", {OLLAMA + "llama3.2/manifests/3b": (200, [2]),
                                        "https://ollama.com/library/llama3.2": (200, BADGE.format("tools"))})
        self.assertEqual((r["vision"], r["tools"]), (False, True))

    def test_zonder_maat_kies_een_versie(self):
        r = self.lookup("qwen3-vl", {OLLAMA + "qwen3-vl/manifests/4b": (200, [3]), OLLAMA + "qwen3-vl/manifests/8b": (200, [6])})
        self.assertEqual(r["versions"], [{"name": "qwen3-vl:4b", "size": 3}, {"name": "qwen3-vl:8b", "size": 6}])

    def test_bestaat_niet_met_suggestie(self):
        r = self.lookup("qwen3-v1:8b", {})
        self.assertEqual((r["found"], r["suggestion"]), (False, "qwen3-vl:8b"))

    def test_hugging_face_url_wordt_hf_co_en_latest(self):
        r = self.lookup("https://huggingface.co/unsloth/Qwen3-VL-8B-Instruct-GGUF", {HF + "latest": (200, [4, 1])})
        self.assertEqual(r, {"source": "huggingface", "name": "hf.co/unsloth/Qwen3-VL-8B-Instruct-GGUF:latest", "found": True,
                             "url": "https://huggingface.co/unsloth/Qwen3-VL-8B-Instruct-GGUF", "size": 5, "vision": None, "tools": None})

    def test_hugging_face_fouten(self):
        bad_tag = self.lookup("hf.co/unsloth/Qwen3-VL-8B-Instruct-GGUF:Q9", {HF + "Q9": (400, '{"error":"...not a valid quantization scheme..."}')})
        self.assertIn("Versie Q9 bestaat niet", bad_tag["reason"])
        no_gguf = self.lookup("hf.co/unsloth/Qwen3-VL-8B-Instruct-GGUF", {HF + "latest": (400, '{"error":"Repository is not GGUF"}')})
        self.assertIn("geen GGUF", no_gguf["reason"])
        missing = self.lookup("hf.co/unsloth/Qwen3-VL-8B-Instruct-GGUF", {HF + "latest": (401, "Invalid username or password.")})
        self.assertEqual(missing["reason"], "Niet gevonden op Hugging Face.")

    def test_rare_namen_gaan_niet_het_netwerk_op(self):
        for name in ["../etc", "evil.com/x/y:1", "a b", "hf.co/x"]:
            self.assertEqual(self.lookup(name, {})["found"], False, name)
            self.assertEqual(self.asked, [], name)

    def test_toevoegen_laat_alleen_hf_co_als_host_toe(self):
        from pydantic import ValidationError
        from app.routes.ai import ChatModelIn
        for ok in ["qwen3-vl:8b", "user/model:tag", "hf.co/unsloth/Qwen3-VL-8B-Instruct-GGUF:Q8_0"]:
            ChatModelIn(name=ok)
        for bad in ["evil.com/a/b", "https://hf.co/a/b", "hf.co/a/b/c"]:
            with self.assertRaises(ValidationError, msg=bad):
                ChatModelIn(name=bad)


if __name__ == "__main__":
    unittest.main()
