from pathlib import Path
import tempfile
import unittest

from scripts.evaluate_pe_runtime import tls_callback_rvas, verify_tls_dispatch, write_symbols
from tests.test_pe_loader import BASE, FixturePE


def image_with_tls():
    pe = FixturePE()
    pe.directory("tls", 0x2000, 40)
    pe.put(0x2000, "<4Q2I", 0, 0, 0, BASE + 0x2040, 0, 0)
    pe.put(0x2040, "<4Q", BASE + 0x1008, BASE + 0x1000, BASE + 0x1008, 0)
    return pe


class RuntimeEvalTests(unittest.TestCase):
    def test_tls_order_and_duplicate_callback(self):
        image = image_with_tls().image()
        self.assertEqual(tls_callback_rvas(image), [0x1008, 0x1000, 0x1008])
        self.assertEqual(tls_callback_rvas(FixturePE().image()), [])
        with tempfile.TemporaryDirectory() as directory:
            seeds = Path(directory) / "seeds"
            write_symbols(seeds, image)
            self.assertEqual((seeds / "functions.tsv").read_text().splitlines(),
                             ["entry", "140001008", "140001000"])

    def test_rejects_noncode_and_unterminated_callback_tables(self):
        pe = image_with_tls()
        pe.put(0x2040, "<Q", BASE + 0x2100)
        with self.assertRaisesRegex(ValueError, "executable sections"):
            tls_callback_rvas(pe.image())
        pe.put(0x2000, "<4Q2I", 0, 0, 0, BASE + 0x23f8, 0, 0)
        pe.put(0x23f8, "<Q", BASE + 0x1000)
        with self.assertRaisesRegex(ValueError, "unterminated"):
            tls_callback_rvas(pe.image())

    def test_requires_an_emitted_destination_for_each_callback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "probe.exe"
            table = root / "table.cpp"
            image.write_bytes(image_with_tls().data)
            rows = "  {0x140001000u, &gen::f_140001000},\n"
            table.write_text(rows, encoding="ascii")
            with self.assertRaisesRegex(ValueError, "was not emitted"):
                verify_tls_dispatch(table, [image])
            table.write_text(rows + "  {0x140001008u, &gen::f_140001008},\n", encoding="ascii")
            self.assertEqual(verify_tls_dispatch(table, [image]), {"probe.exe": [0x1008, 0x1000, 0x1008]})
