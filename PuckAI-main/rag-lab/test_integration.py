"""Offline wiring tests. Uses a fake Chroma client, not real embeddings or NHL data."""
import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from retrieval import search_passages


class FakeCollection:
    def __init__(self):
        self.rows = {}

    def upsert(self, ids, documents, metadatas):
        self.rows.update(zip(ids, zip(documents, metadatas)))

    def get(self, where=None, include=None):
        return {"ids": [i for i, (_, meta) in self.rows.items()
                        if not where or all(meta.get(k) == v for k, v in where.items())]}

    def count(self):
        return len(self.rows)

    def delete(self, ids):
        for i in ids:
            del self.rows[i]

    def query(self, query_texts, n_results, where=None, include=None):
        # Deterministic dummy retrieval; tests routing and result shape, not relevance quality.
        rows = [self.rows[i] for i in self.get(where=where)["ids"][:n_results]]
        return {"documents": [[text for text, _ in rows]],
                "metadatas": [[meta for _, meta in rows]],
                "distances": [[0.1 + i for i in range(len(rows))]]}


class IntegrationTests(unittest.TestCase):
    def test_combined_index_and_refresh(self):
        collection = FakeCollection()
        names = []

        def open_collection(name):
            names.append(name)
            return collection

        fake_chroma = types.SimpleNamespace(PersistentClient=lambda **kw: types.SimpleNamespace(
            get_or_create_collection=open_collection))
        spec = importlib.util.spec_from_file_location("puck_index_test", Path(__file__).with_name("index.py"))
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"chromadb": fake_chroma}):
            spec.loader.exec_module(module)
        original_make_chunks = module.make_chunks
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rules, api = root / "corpus", root / "data"
            rules.mkdir()
            api.mkdir()
            (rules / "section04-types-of-penalties.txt").write_text("Rule 16.1: A minor penalty is two minutes.", encoding="utf-8")
            source = "Source: https://example.invalid/api. Retrieved 2026-12-01 12:00 EST."
            snapshot = api / "nhl-skater-leaders.txt"
            snapshot.write_text(source + "\n\nGoals leaders: Test Player 30 goals.\n\nOld extra paragraph.", encoding="utf-8")
            with patch.object(module, "make_chunks", wraps=lambda api_data: original_make_chunks(rules, api_data)), patch.object(module, "CORPUS", rules), patch.object(module, "DB_PATH", root / "db"):
                module.build_index(api)
                self.assertEqual(collection.count(), 3)
                self.assertEqual(names, ["notes"])
                hits = search_passages(collection, "Who leads in goals and how long is a minor penalty?")
                self.assertEqual({meta["source_type"] for _, meta, _ in hits}, {"rulebook", "api"})
                self.assertTrue(any("two minutes" in text for text, _, _ in hits))
                self.assertTrue(any("30 goals" in text and source in text for text, _, _ in hits))
                snapshot.write_text(source + "\n\nGoals leaders: Test Player 31 goals.", encoding="utf-8")
                module.build_index(api)
                self.assertEqual(collection.count(), 2)
                all_text = " ".join(text for text, _ in collection.rows.values())
                self.assertIn("31 goals", all_text)
                self.assertNotIn("30 goals", all_text)
                self.assertNotIn("Old extra paragraph", all_text)
                snapshot.unlink()
                module.build_index(api)
                self.assertEqual(collection.count(), 1)
                self.assertEqual(search_passages(collection, "minor penalty")[0][1]["source_type"], "rulebook")

    def test_legacy_index(self):
        collection = FakeCollection()
        collection.upsert(["rule-1"], ["Rule 1.3"], [{"source": "section01-playing-area.txt"}])
        self.assertEqual(search_passages(collection, "boards")[0][0], "Rule 1.3")


if __name__ == "__main__":
    unittest.main()
