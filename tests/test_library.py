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


if __name__ == "__main__":
    unittest.main()
