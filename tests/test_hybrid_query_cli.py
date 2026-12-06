import unittest
from unittest.mock import patch

from src.scripts.run_hybrid_query import parse_args


class HybridQueryProfileTests(unittest.TestCase):
    def test_distance_decay_defaults_and_explicit_overrides(self):
        base = ["run_hybrid_query", "--query", "pizza", "--latitude", "36.12",
                "--longitude", "-115.17"]
        cases = [
            ([], 25.0, 5.0),
            (["--radius-miles", "8"], 8.0, 5.0),
            (["--profile", "lazy"], 10.0, 10.0),
            (["--profile", "moderate"], 20.0, 20.0),
            (["--profile", "foodie"], 25.0, 25.0),
            (["--profile", "lazy", "--radius-miles", "8"], 8.0, 8.0),
            (["--profile", "lazy", "--radius-miles", "8",
              "--decay-scale-miles", "3"], 8.0, 3.0),
        ]
        for flags, radius, scale in cases:
            with self.subTest(flags=flags), patch("sys.argv", base + flags):
                args = parse_args()
                self.assertEqual((args.radius_miles, args.decay_scale_miles), (radius, scale))
