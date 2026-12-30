"""Tests for the weight parsing utility"""
import pytest
from services.normalization.weight_parser import extract_weight_from_name, parse_weight, split_package_size


class TestParseWeight:
    """Test parse_weight() function"""

    def test_grams_integer(self):
        label, grams = parse_weight("7g")
        assert label == "7g"
        assert grams == 7.0

    def test_grams_decimal(self):
        label, grams = parse_weight("3.5g")
        assert label == "3.5g"
        assert grams == 3.5

    def test_grams_with_space(self):
        label, grams = parse_weight("3.5 g")
        assert label == "3.5g"
        assert grams == 3.5

    def test_ounce(self):
        label, grams = parse_weight("1oz")
        assert label == "1oz"
        assert grams == 28.0

    def test_ounce_with_space(self):
        label, grams = parse_weight("1 oz")
        assert label == "1oz"
        assert grams == 28.0

    def test_half_ounce(self):
        label, grams = parse_weight("0.5oz")
        assert label == "0.5oz"
        assert grams == 14.0

    def test_milligrams(self):
        label, grams = parse_weight("100mg")
        assert label == "100mg"
        assert grams == 0.1

    def test_milligrams_large(self):
        label, grams = parse_weight("500mg")
        assert label == "500mg"
        assert grams == 0.5

    def test_fraction_eighth(self):
        label, grams = parse_weight("1/8 oz")
        assert label == "3.5g"
        assert grams == 3.5

    def test_fraction_quarter(self):
        label, grams = parse_weight("1/4 oz")
        assert label == "7g"
        assert grams == 7.0

    def test_fraction_half(self):
        label, grams = parse_weight("1/2 oz")
        assert label == "14g"
        assert grams == 14.0

    def test_named_eighth(self):
        label, grams = parse_weight("eighth")
        assert label == "3.5g"
        assert grams == 3.5

    def test_named_quarter(self):
        label, grams = parse_weight("quarter")
        assert label == "7g"
        assert grams == 7.0

    def test_named_half(self):
        label, grams = parse_weight("half")
        assert label == "14g"
        assert grams == 14.0

    def test_none_input(self):
        label, grams = parse_weight(None)
        assert label is None
        assert grams is None

    def test_empty_string(self):
        label, grams = parse_weight("")
        assert label is None
        assert grams is None

    def test_unparseable(self):
        label, grams = parse_weight("large")
        assert label is None
        assert grams is None

    def test_case_insensitive(self):
        label, grams = parse_weight("3.5G")
        assert label == "3.5g"
        assert grams == 3.5

    def test_ounce_uppercase(self):
        label, grams = parse_weight("1OZ")
        assert label == "1oz"
        assert grams == 28.0


class TestExtractWeightFromName:
    """Test extract_weight_from_name() function"""

    def test_weight_at_end(self):
        name, label, grams = extract_weight_from_name("Blue Dream 3.5g")
        assert "Blue Dream" in name
        assert label == "3.5g"
        assert grams == 3.5

    def test_weight_with_dash(self):
        name, label, grams = extract_weight_from_name("Blue Dream - 1oz")
        assert "Blue Dream" in name
        assert label == "1oz"
        assert grams == 28.0

    def test_no_weight_in_name(self):
        name, label, grams = extract_weight_from_name("Blue Dream")
        assert name == "Blue Dream"
        assert label is None
        assert grams is None

    def test_weight_in_parens(self):
        name, label, grams = extract_weight_from_name("Blue Dream (3.5g)")
        assert "Blue Dream" in name
        assert label == "3.5g"
        assert grams == 3.5


class TestSplitPackageSize:
    """Taking the size out of the names of products sold by weight"""

    @pytest.mark.parametrize("name, weight, expected", [
        ("Betty Flower 28g OG KUSH Price", "28g", ("Betty Flower OG KUSH Price", "28g")),
        ("Off Gas – 7g Indoor Flower", "7g", ("Off Gas – Indoor Flower", "7g")),
        ("Focus – Strawberry Cough – 0.5g – Cartridge", "0.5g", ("Focus – Strawberry Cough – Cartridge", "0.5g")),
        ("Cedar | Papaya .5g | Vape Cart", ".5g", ("Cedar | Papaya | Vape Cart", ".5g")),
        ("Watermelon [.5g] Cartridge", "0.5g", ("Watermelon Cartridge", ".5g")),
        ("Riverside Farm Vape 500mg BLUEBERRY DIESEL", "0.5g", ("Riverside Farm Vape BLUEBERRY DIESEL", "500mg")),
        # The store's own weight field is wrong or empty
        ("Betty Flower 28g TIGER BOMB", "3.5g", ("Betty Flower TIGER BOMB", "28g")),
        ("Black Ube 1g | Vape Cart", "N/A", ("Black Ube | Vape Cart", "1g")),
        # A single pre-roll is no pack
        ("Blue Dream 1g Pre-Roll", "0.5g", ("Blue Dream Pre-Roll", "1g")),
    ])
    def test_size_leaves_the_name(self, name, weight, expected):
        assert split_package_size(name, weight) == expected

    @pytest.mark.parametrize("name, weight", [
        ("Blue Dream", "3.5g"),
        ("GG4 x 88G13HP", "14g"),
        ("Cherry Pie (330mg THC / 303mg CBG) Cartridge", "1g"),
        ("Distillate Syringe 800mg", "1g"),
        ("Blue Dream 0.5g 2pk", "1g"),
        ("Blue Dream 0.5g 2-pack", "1g"),
        ("Blue Dream 0.5g x 2", "1g"),
        ("Blue Dream 0.5g Pack of 2", "1g"),
        ("Blue Dream 2 x 0.5g", "1g"),
        ("Blue Dream 1/8 oz", "3.5g"),
        ("Blue Dream 1 / 8 oz", "3.5g"),
        ("Blue Dream 0.5g (2)", "1g"),
        ("Blue Dream 0.5g Twin Pack", "1g"),
        ("Blue Dream 0.5g Double Pack", "1g"),
        ("Blue Dream 0.5g 2 Pre-Rolls", "1g"),
        ("Blue Dream 0.5g 2 Joints", "1g"),
        ("Blue Dream 0.5 g \u00d7 2", "1g"),
        ("Blue Dream 2\u00d70.5g", "1g"),
        ("Blue Dream 1g or 2g", "1g"),
        ("3.5g", "3.5g"),
    ])
    def test_unclear_names_stay(self, name, weight):
        assert split_package_size(name, weight) == (name, weight)

    def test_bare_decimal(self):
        """ '.5g' used to be read as 5 grams"""
        assert parse_weight(".5g") == ("0.5g", 0.5)
        assert parse_weight("1gm") == ("1g", 1.0)
