import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src import grouping, library


class CategoryChanges(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.config = {**library.DEFAULT, "library": str(self.root), "categories": ["Source", "Target"]}
        library.update(self.config)
        for name in ("2026-J-Paper.pdf", "2026-J-Paper-SI1.pdf", "2026-J-Paper-SI2.pdf", "2026-J-Other.pdf"):
            (self.root / "Source" / name).write_bytes(name.encode())
        self.papers, self.identity = library.update(self.config)
        self.ids = [p["id"] for p in self.papers]

    def change(self, action="move", target="Target", **kwargs):
        catalog = self.root/".shanhai/catalog.json"
        with library.locked(self.root):
            papers = json.loads(catalog.read_text("utf8"))
            request = {"revision": grouping.revision(papers, grouping.categories(self.root)),
                       "action": action, "ids": self.ids, "target": target, **kwargs}
            def publish(rows, groups):
                library.write_json(catalog, rows)
                library.write_page(self.root, rows, groups, self.identity, self.config["port"])
            return grouping.apply(self.root, papers, request, publish)

    def test_create_rename_move_and_rescan(self):
        self.change("create","Empty")
        self.assertIn("Empty", grouping.categories(self.root))
        self.change()
        self.change("rename","Renamed",source="Target")
        self.assertEqual(4,len(list((self.root/"Renamed").glob("*.pdf"))))
        papers,_ = library.update(self.config)
        self.assertFalse((self.root/"Target").exists())
        self.assertEqual(self.ids, [p["id"] for p in papers])
        self.assertEqual({"Renamed"}, {p["category"] for p in papers})

    def test_preflight_and_rollback(self):
        src = self.root/"Source"
        dest = self.root/"Target"
        si = next(src.glob("*SI2.pdf"))
        collision = dest/si.name
        collision.write_bytes(b"existing")
        with self.assertRaises(grouping.Conflict):
            self.change()
        self.assertEqual(b"existing", collision.read_bytes())
        collision.unlink()
        si.rename(si.with_suffix(".hold"))
        with self.assertRaises(grouping.Conflict):
            self.change()
        si.with_suffix(".hold").rename(si)
        index_before = (self.root/"index.html").read_bytes()
        with patch("src.library.write_page", side_effect=OSError("index busy")):
            with self.assertRaisesRegex(OSError, "index busy"):
                self.change()
        self.assertEqual(4, len(list(src.glob("*.pdf"))))
        self.assertFalse(list(dest.iterdir()))
        self.assertEqual(index_before, (self.root/"index.html").read_bytes())
        with self.assertRaises(grouping.Conflict):
            self.change(revision="outdated")
