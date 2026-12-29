import json, tempfile, unittest
from pathlib import Path
import sync


def item(i, title="T", author="A"):
    return {"id": i, "title": title, "author": author}


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.pictures = {"a1": b"one", "b2": b"two", "c3": b"one"}
        self.fetched = []

    def run_sync(self, items, full=False):
        def fetch(i):
            self.fetched.append(i)
            return self.pictures.get(i)

        render = lambda data: (b"t:" + data, b"c:" + data)
        sync.sync(self.dir, items, fetch, render, cap=len(items) if full else 200)
        return [x["id"] for x in json.loads((self.dir / "index.json").read_text())["items"]]

    def test_each_picture_is_kept_once_and_never_fetched_again(self):
        self.assertEqual(self.run_sync([item("a1"), item("b2"), item("c3")]), ["a1", "b2"])
        self.assertEqual((self.dir / "thumbs/a1.jpg").read_bytes(), b"t:one")
        self.assertEqual((self.dir / "covers/b2.jpg").read_bytes(), b"c:two")
        self.assertFalse((self.dir / "covers/c3.jpg").exists(), "cùng ảnh, khác mã")
        self.fetched = []
        self.run_sync([item("a1"), item("b2"), item("c3")])
        self.assertEqual(self.fetched, [], "đã biết thì không tải lại, kể cả bản trùng")

    def test_what_the_source_removed_is_removed_and_a_twin_takes_its_place(self):
        self.run_sync([item("a1"), item("b2"), item("c3")])
        self.assertEqual(self.run_sync([item("b2"), item("c3")]), ["b2", "c3"])
        self.assertFalse((self.dir / "covers/a1.jpg").exists())

    def test_a_truncated_list_removes_nothing(self):
        self.run_sync([item("a1"), item("b2")])
        self.assertEqual(self.run_sync([item("b2")], full=True), ["b2", "a1"])

    def test_bad_ids_and_failed_downloads_are_skipped(self):
        self.assertEqual(self.run_sync([item("../x"), item("zz"), item("a1", "  X\n Y ")]), ["a1"])
        self.assertEqual(json.loads((self.dir / "index.json").read_text())["items"][0]["title"], "X Y")

    def test_an_empty_list_changes_nothing(self):
        self.run_sync([item("a1")])
        with self.assertRaises(SystemExit):
            self.run_sync([])
        self.assertTrue((self.dir / "covers/a1.jpg").exists())


if __name__ == "__main__":
    unittest.main()
