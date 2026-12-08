import tempfile
import unittest
from pathlib import Path

from graft import donor_of, graft, partitions_of

APEX = "product/apex/com.google.android.gmssystem*.apex"


def tree(files: dict[str, str]) -> Path:
    root = Path(tempfile.mkdtemp())
    for rel, body in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(body)
    return root


class TestGraft(unittest.TestCase):
    def test_donor_file_replaces_ours_even_under_another_name(self):
        ours = tree({"product/apex/com.google.android.gmssystem.prodvic.apex": "64",
                     "product/app/Keep/Keep.apk": "keep"})
        theirs = tree({"product/apex/com.google.android.gmssystem.prod.apex": "64+32"})
        removed, added = graft(ours, theirs, [APEX])
        self.assertEqual(removed, ["product/apex/com.google.android.gmssystem.prodvic.apex"])
        self.assertEqual(added, ["product/apex/com.google.android.gmssystem.prod.apex"])
        self.assertFalse((ours / removed[0]).exists())
        self.assertEqual((ours / added[0]).read_text(), "64+32")
        self.assertEqual((ours / "product/app/Keep/Keep.apk").read_text(), "keep")

    def test_donor_without_the_file_fails_and_leaves_ours_alone(self):
        ours = tree({"product/apex/com.google.android.gmssystem.prodvic.apex": "64"})
        theirs = tree({"product/app/Other/Other.apk": "x"})
        with self.assertRaises(LookupError):
            graft(ours, theirs, [APEX])
        self.assertTrue((ours / "product/apex/com.google.android.gmssystem.prodvic.apex").exists())

    def test_partitions_are_the_globs_first_components(self):
        self.assertEqual(partitions_of([APEX, "system_ext/priv-app/X/**", "product/etc/a.xml"]),
                         ["product", "system_ext"])


class TestDonorOf(unittest.TestCase):
    def write(self, body):
        p = Path(tempfile.mkdtemp()) / "a17.yaml"
        p.write_text(body)
        return p

    def test_reads_the_donor(self):
        p = self.write("android:\n  device: kodiak\n  donor:\n    device: bluejay\n"
                       f"    files:\n      - {APEX}\n")
        self.assertEqual(donor_of(p), {"device": "bluejay", "files": [APEX]})

    def test_none_declared(self):
        self.assertEqual(donor_of(self.write("android:\n  device: kodiak\n")), {})

    def test_a_donor_with_no_files_is_no_donor(self):
        self.assertEqual(donor_of(self.write(
            "android:\n  donor:\n    device: bluejay\n")), {})

    def test_unreadable_file_does_not_raise(self):
        self.assertEqual(donor_of(Path("/nope/a17.yaml")), {})

    def test_a17_takes_the_gms_apex_from_a_32_bit_capable_device(self):
        # kodiak's apex is arm64-only; without the donor GMS does not install
        # on a 32+64-bit phone.
        p = Path(__file__).parent.parent / "packages" / "a17.yaml"
        self.assertEqual(donor_of(p).get("device"), "bluejay")
        self.assertIn(APEX, donor_of(p)["files"])


if __name__ == "__main__":
    unittest.main()
