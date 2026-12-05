import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.text_cleaning import clean_review_text, decode_byte_literal, format_address


class TextCleaningTests(unittest.TestCase):
    def test_decode_byte_literal_apostrophe_double_quotes(self):
        self.assertEqual(decode_byte_literal('b"Rubio\'s"'), "Rubio's")
        self.assertEqual(decode_byte_literal('b"Ming\'s Table"'), "Ming's Table")

    def test_decode_byte_literal_single_quotes(self):
        self.assertEqual(decode_byte_literal("b'Simple Cafe'"), "Simple Cafe")

    def test_decode_byte_literal_utf8_hex_escapes(self):
        self.assertEqual(
            decode_byte_literal('b"1408 Rue de l\'\\xc3\\x89glise"'),
            "1408 Rue de l'Église",
        )
        self.assertEqual(
            decode_byte_literal('b"L\'\\xc3\\x8ele-Perrot"'),
            "L'Île-Perrot",
        )

    def test_decode_unwrapped_utf8_hex_escapes_and_escaped_apostrophe(self):
        self.assertEqual(decode_byte_literal("Montr\\xc3\\xa9al"), "Montréal")
        self.assertEqual(
            decode_byte_literal("B\\xc3\\xa2ton Rouge Steakhouse & Bar"),
            "Bâton Rouge Steakhouse & Bar",
        )
        self.assertEqual(
            decode_byte_literal('Rudy\\\'s "Country Store" and Bar-B-Q'),
            'Rudy\'s "Country Store" and Bar-B-Q',
        )

    def test_decode_byte_literal_passthrough_none_nan_and_malformed(self):
        self.assertEqual(decode_byte_literal("Joe's Pizza"), "Joe's Pizza")
        self.assertEqual(decode_byte_literal(None), "")
        self.assertEqual(decode_byte_literal(float("nan")), "")
        self.assertEqual(decode_byte_literal('b"unterminated'), 'b"unterminated')
        self.assertEqual(decode_byte_literal('b"\\xff\\xfe"'), 'b"\\xff\\xfe"')

    def test_format_address_handles_missing_street_and_decodes_parts(self):
        self.assertEqual(format_address(None, "Las Vegas", "NV"), "Las Vegas, NV")
        self.assertEqual(format_address(float("nan"), "Las Vegas", "NV"), "Las Vegas, NV")
        self.assertEqual(format_address("", "Las Vegas", "NV"), "Las Vegas, NV")
        self.assertEqual(
            format_address("123 Main St", "Las Vegas", "NV"),
            "123 Main St, Las Vegas, NV",
        )
        self.assertEqual(
            format_address('b"1408 Rue de l\'\\xc3\\x89glise"', "Montr\\xc3\\xa9al", "QC"),
            "1408 Rue de l'Église, Montréal, QC",
        )

    def test_clean_review_text_normalizes_literal_newlines_and_hex_escapes(self):
        self.assertEqual(
            clean_review_text("Great pizza.\\n\\nFast service.\\nWill return!"),
            "Great pizza. Fast service. Will return!",
        )
        self.assertEqual(
            clean_review_text("The caf\\xc3\\xa9 has lovely d\\xc3\\xa9cor."),
            "The café has lovely décor.",
        )
        self.assertEqual(clean_review_text(None), "")
        self.assertEqual(clean_review_text(math.nan), "")


class PreprocessingScriptCleaningTests(unittest.TestCase):
    def _write_sample_csv(self, directory: Path) -> Path:
        csv_path = directory / "restaurant_reviews.csv"
        header = (
            "business_id,name,address,city,state,postal_code,latitude,longitude,"
            "stars,review_count,is_open,label,attributes,review\n"
        )
        rows = [
            (
                'id-1,"b""Giovanni\'s Hole In The Wall""",,"Montr\\xc3\\xa9al",QC,H1A 1A1,'
                '45.5,-73.5,4.5,100,1,italian,'
                '"{""OutdoorSeating"": ""True"", ""GoodForKids"": ""False"", ""RestaurantsPriceRange2"": ""2""}",'
                '"Line one\\n\\nLine two at the caf\\xc3\\xa9."\n'
            ),
            (
                'id-2,"b""L\'Entrep\\xc3\\xb4t""","b""1408 Rue de l\'\\xc3\\x89glise""","b""L\'\\xc3\\x8ele-Perrot""",QC,J7V 1A1,'
                '45.39,-73.95,4.0,50,1,french,"{}",Great spot.\n'
            ),
        ]
        csv_path.write_text(header + "".join(rows), encoding="utf-8")
        return csv_path

    def test_prepare_lucene_docs_cleans_tier1_fields(self):
        from src.scripts.prepare_lucene_docs import prepare

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            self._write_sample_csv(tmp_path)
            out_dir = tmp_path / "out"
            prepare(str(tmp_path), str(out_dir))

            docs = [
                json.loads(line)
                for line in (out_dir / "restaurants.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(len(docs), 2)
            self.assertEqual(docs[0]["name"], "Giovanni's Hole In The Wall")
            self.assertEqual(docs[0]["address"], "Montréal, QC")
            self.assertNotIn("\\n", docs[0]["contents"])
            self.assertIn("Montréal", docs[0]["contents"])
            self.assertIn("café", docs[0]["contents"])

            self.assertEqual(docs[1]["name"], "L'Entrepôt")
            self.assertEqual(docs[1]["address"], "1408 Rue de l'Église, L'Île-Perrot, QC")

    def test_create_geojson_cleans_fields_and_preserves_bool_attrs(self):
        from src.geo.create_geojson_from_pose import csv_to_geojson

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            csv_path = self._write_sample_csv(tmp_path)
            geojson_path = tmp_path / "out.geojson"
            csv_to_geojson(str(csv_path), str(geojson_path))

            data = json.loads(geojson_path.read_text(encoding="utf-8"))
            self.assertEqual(len(data["features"]), 2)
            p0 = data["features"][0]["properties"]
            self.assertEqual(p0["name"], "Giovanni's Hole In The Wall")
            self.assertEqual(p0["address"], "")
            self.assertEqual(p0["city"], "Montréal")
            self.assertIs(p0["OutdoorSeating"], True)
            self.assertIs(p0["GoodForKids"], False)

            p1 = data["features"][1]["properties"]
            self.assertEqual(p1["name"], "L'Entrepôt")
            self.assertEqual(p1["address"], "1408 Rue de l'Église")
            self.assertEqual(p1["city"], "L'Île-Perrot")

    def test_create_geojson_script_supports_direct_cli_invocation(self):
        repo_root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import runpy, sys; "
                    f"sys.path[0] = {str(repo_root / 'src/geo')!r}; "
                    "import create_geojson_from_pose as mod; "
                    "assert hasattr(mod, 'csv_to_geojson')"
                ),
            ],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)


if __name__ == "__main__":
    unittest.main()
