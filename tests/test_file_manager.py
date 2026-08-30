"""Tests for file_manager.py"""

import os
import sys
import unittest

# Ensure the module under test is importable from the repo root
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from file_manager import (
    copy,
    delete,
    info,
    list_dir,
    main,
    mkdir,
    move,
    search,
)


class TestListDir(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create(self, name, content=""):
        path = os.path.join(self.tmp, name)
        with open(path, "w") as f:
            f.write(content)
        return path

    def test_lists_files(self):
        self._create("alpha.txt", "a")
        self._create("beta.txt", "bb")
        entries = list_dir(self.tmp)
        names = [e["name"] for e in entries]
        self.assertIn("alpha.txt", names)
        self.assertIn("beta.txt", names)

    def test_hides_dotfiles_by_default(self):
        self._create(".hidden")
        self._create("visible.txt")
        entries = list_dir(self.tmp)
        names = [e["name"] for e in entries]
        self.assertNotIn(".hidden", names)
        self.assertIn("visible.txt", names)

    def test_shows_dotfiles_with_flag(self):
        self._create(".hidden")
        entries = list_dir(self.tmp, show_hidden=True)
        names = [e["name"] for e in entries]
        self.assertIn(".hidden", names)

    def test_entry_has_expected_keys(self):
        self._create("f.txt")
        entries = list_dir(self.tmp)
        self.assertEqual(set(entries[0].keys()), {"name", "type", "size", "modified"})

    def test_raises_on_non_directory(self):
        p = self._create("notadir.txt")
        with self.assertRaises(NotADirectoryError):
            list_dir(p)


class TestCopy(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _path(self, name):
        return os.path.join(self.tmp, name)

    def test_copy_file(self):
        src = self._path("src.txt")
        dst = self._path("dst.txt")
        with open(src, "w") as f:
            f.write("hello")
        copy(src, dst)
        with open(dst) as f:
            self.assertEqual(f.read(), "hello")

    def test_copy_into_directory(self):
        src = self._path("src.txt")
        dstdir = self._path("subdir")
        os.mkdir(dstdir)
        with open(src, "w") as f:
            f.write("data")
        result = copy(src, dstdir)
        self.assertTrue(os.path.isfile(result))
        self.assertEqual(os.path.basename(result), "src.txt")

    def test_copy_raises_if_dst_exists_without_overwrite(self):
        src = self._path("src.txt")
        dst = self._path("dst.txt")
        for p in (src, dst):
            with open(p, "w") as f:
                f.write("x")
        with self.assertRaises(FileExistsError):
            copy(src, dst)

    def test_copy_overwrites_with_flag(self):
        src = self._path("src.txt")
        dst = self._path("dst.txt")
        with open(src, "w") as f:
            f.write("new")
        with open(dst, "w") as f:
            f.write("old")
        copy(src, dst, overwrite=True)
        with open(dst) as f:
            self.assertEqual(f.read(), "new")

    def test_copy_directory(self):
        srcdir = self._path("srcdir")
        os.mkdir(srcdir)
        with open(os.path.join(srcdir, "file.txt"), "w") as f:
            f.write("inner")
        dstdir = self._path("dstdir")
        copy(srcdir, dstdir)
        self.assertTrue(os.path.isfile(os.path.join(dstdir, "file.txt")))

    def test_copy_raises_if_src_missing(self):
        with self.assertRaises(FileNotFoundError):
            copy(self._path("nonexistent.txt"), self._path("dst.txt"))


class TestMove(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _path(self, name):
        return os.path.join(self.tmp, name)

    def test_move_file(self):
        src = self._path("src.txt")
        dst = self._path("dst.txt")
        with open(src, "w") as f:
            f.write("content")
        move(src, dst)
        self.assertFalse(os.path.exists(src))
        self.assertTrue(os.path.isfile(dst))

    def test_move_raises_if_dst_exists_without_overwrite(self):
        src = self._path("src.txt")
        dst = self._path("dst.txt")
        for p in (src, dst):
            with open(p, "w") as f:
                f.write("x")
        with self.assertRaises(FileExistsError):
            move(src, dst)


class TestDelete(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _path(self, name):
        return os.path.join(self.tmp, name)

    def test_delete_file(self):
        p = self._path("f.txt")
        with open(p, "w") as f:
            f.write("x")
        delete(p)
        self.assertFalse(os.path.exists(p))

    def test_delete_directory_requires_recursive(self):
        d = self._path("subdir")
        os.mkdir(d)
        with self.assertRaises(IsADirectoryError):
            delete(d)

    def test_delete_directory_recursive(self):
        d = self._path("subdir")
        os.makedirs(os.path.join(d, "nested"))
        delete(d, recursive=True)
        self.assertFalse(os.path.exists(d))

    def test_delete_raises_if_not_found(self):
        with self.assertRaises(FileNotFoundError):
            delete(self._path("ghost.txt"))


class TestMkdir(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _path(self, name):
        return os.path.join(self.tmp, name)

    def test_create_directory(self):
        d = self._path("newdir")
        mkdir(d)
        self.assertTrue(os.path.isdir(d))

    def test_raises_if_already_exists(self):
        d = self._path("existing")
        os.mkdir(d)
        with self.assertRaises(FileExistsError):
            mkdir(d)

    def test_parents(self):
        d = self._path("a/b/c")
        mkdir(d, parents=True)
        self.assertTrue(os.path.isdir(d))


class TestSearch(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()
        with open(os.path.join(self.tmp, "alpha.py"), "w") as f:
            f.write("")
        with open(os.path.join(self.tmp, "beta.txt"), "w") as f:
            f.write("")
        sub = os.path.join(self.tmp, "sub")
        os.mkdir(sub)
        with open(os.path.join(sub, "gamma.py"), "w") as f:
            f.write("")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_recursive_search(self):
        results = search(self.tmp, "*.py")
        names = [os.path.basename(r) for r in results]
        self.assertIn("alpha.py", names)
        self.assertIn("gamma.py", names)
        self.assertNotIn("beta.txt", names)

    def test_non_recursive_search(self):
        results = search(self.tmp, "*.py", recursive=False)
        names = [os.path.basename(r) for r in results]
        self.assertIn("alpha.py", names)
        self.assertNotIn("gamma.py", names)

    def test_no_matches(self):
        results = search(self.tmp, "*.xyz")
        self.assertEqual(results, [])

    def test_raises_on_non_directory(self):
        p = os.path.join(self.tmp, "alpha.py")
        with self.assertRaises(NotADirectoryError):
            search(p, "*.py")


class TestInfo(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_info_file(self):
        p = os.path.join(self.tmp, "f.txt")
        with open(p, "w") as f:
            f.write("hello world")
        details = info(p)
        self.assertEqual(details["type"], "file")
        self.assertEqual(details["size"], 11)
        self.assertIn("permissions", details)

    def test_info_directory(self):
        details = info(self.tmp)
        self.assertEqual(details["type"], "directory")

    def test_raises_if_not_found(self):
        with self.assertRaises(FileNotFoundError):
            info(os.path.join(self.tmp, "nonexistent"))


class TestCLI(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _path(self, name):
        return os.path.join(self.tmp, name)

    def test_list_command(self):
        with open(self._path("f.txt"), "w") as f:
            f.write("")
        rc = main(["list", self.tmp])
        self.assertEqual(rc, 0)

    def test_mkdir_command(self):
        d = self._path("newdir")
        rc = main(["mkdir", d])
        self.assertEqual(rc, 0)
        self.assertTrue(os.path.isdir(d))

    def test_copy_command(self):
        src = self._path("src.txt")
        dst = self._path("dst.txt")
        with open(src, "w") as f:
            f.write("x")
        rc = main(["copy", src, dst])
        self.assertEqual(rc, 0)
        self.assertTrue(os.path.isfile(dst))

    def test_move_command(self):
        src = self._path("src.txt")
        dst = self._path("dst.txt")
        with open(src, "w") as f:
            f.write("x")
        rc = main(["move", src, dst])
        self.assertEqual(rc, 0)
        self.assertFalse(os.path.exists(src))

    def test_delete_command(self):
        p = self._path("del.txt")
        with open(p, "w") as f:
            f.write("x")
        rc = main(["delete", p])
        self.assertEqual(rc, 0)
        self.assertFalse(os.path.exists(p))

    def test_search_command(self):
        with open(self._path("find_me.txt"), "w") as f:
            f.write("")
        rc = main(["search", "*.txt", self.tmp])
        self.assertEqual(rc, 0)

    def test_info_command(self):
        rc = main(["info", self.tmp])
        self.assertEqual(rc, 0)

    def test_error_returns_nonzero(self):
        rc = main(["list", "/nonexistent/path/xyz"])
        self.assertNotEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
