"""
Weight/quantity parsing utility for cannabis products.

Converts raw weight strings to normalized labels and gram values.
"""
import math
import re
from typing import Tuple, Optional

from services.normalization.product_identity import piece_count


# Conversion factors to grams
_UNIT_TO_GRAMS = {
    "g": 1.0,
    "gm": 1.0,
    "gms": 1.0,
    "gram": 1.0,
    "grams": 1.0,
    "oz": 28.0,
    "ounce": 28.0,
    "ounces": 28.0,
    "mg": 0.001,
    "milligram": 0.001,
    "milligrams": 0.001,
    "lb": 453.592,
    "lbs": 453.592,
}

# Common fractional ounce names
_FRACTION_NAMES = {
    "eighth": 3.5,
    "quarter": 7.0,
    "half": 14.0,
}

# Regex for numeric value + unit  (e.g., "3.5g", "1 oz", "100mg")
_NUMERIC_UNIT_PATTERN = re.compile(
    r'(\d+(?:\.\d+)?|\.\d+)\s*'    # number (integer or decimal, ".5" included)
    r'(g|gms?|gram|grams|oz|ounce|ounces|mg|milligram|milligrams|lb|lbs)\b',
    re.IGNORECASE
)

# Types sold by weight, where another weight is another size of the same product.
# Edibles and the like are left out: their mg is a strength, which some stores
# give per piece and others per package.
SOLD_BY_WEIGHT = frozenset({"flower", "vape", "concentrate"})

# Types whose mg is a strength. Saved per package, see package_strength
SOLD_BY_STRENGTH = frozenset({"edible", "tincture"})

# Labs measure each batch, so the same product is listed at 93mg and at 100mg
_STRENGTH_TOLERANCE = 0.12

_STRENGTH = re.compile(r'^\s*(\d+(?:\.\d+)?|\.\d+)\s*(mg|g)\s*$', re.IGNORECASE)
_MG = r'(\d+(?:\.\d+)?)\s*mg'
_THC_IN_NAME = re.compile(rf'thc\s*:?\s*{_MG}|{_MG}\s*thc', re.IGNORECASE)
_MG_IN_NAME = re.compile(_MG, re.IGNORECASE)

# A size written anywhere in a name, but not a cannabinoid amount ("330mg THC")
_SIZE_IN_NAME = re.compile(
    r'(?<![\w.:/])(?:\d+(?:\.\d+)?|\.\d+)\s*'
    r'(?P<unit>g|gms?|grams?|oz|ounces?|mg)\b(?!\s*(?:thc|cbd|cbg|cbn))',
    re.IGNORECASE
)
# Left alone: pack counts ("2pk", "2-pack", "pack of 2", "0.5g x 2", "0.5g (2)",
# "twin pack", "2 pre-rolls"), where the size may be per piece, and fractions
# ("1 / 8 oz"), whose denominator is no size
_UNCLEAR_SIZE = re.compile(
    r'\b\d+\s*-?\s*(?:x|ct|pk|packs?|counts?|pcs?|pieces?)\b'
    r'|\bpacks?\s+of\s+\d'
    r'|\d\s*(?:g|gms?|grams?|mg|oz)\s*x\s*\d+\b'
    r'|\d\s*\u00d7|\u00d7\s*\d'
    r'|\(\s*\d+\s*\)'
    r'|\b(?:twin|double|triple|duo)[\s-]*packs?\b'
    r'|\b(?:[2-9]|\d{2,})\s*-?\s*(?:pre[\s-]?rolls?|joints?|blunts?|cones?)\b'
    r'|\d\s*/\s*\d+\s*(?:oz|ounces?)\b',
    re.IGNORECASE
)
_EMPTY_BRACKETS = re.compile(r'\(\s*\)|\[\s*\]|\{\s*\}')
_REPEATED_SEPARATORS = re.compile(r'(\s[|–—-])(?:\s+[|–—-](?=\s|$))+')

# Regex for fractional ounces  (e.g., "1/8 oz", "1/4oz")
_FRACTION_UNIT_PATTERN = re.compile(
    r'(\d+)\s*/\s*(\d+)\s*'        # fraction like 1/8
    r'(oz|ounce|ounces)\b',
    re.IGNORECASE
)

# Regex for named fractions  (e.g., "an eighth", "quarter ounce")
_NAMED_FRACTION_PATTERN = re.compile(
    r'\b(eighth|quarter|half)\b',
    re.IGNORECASE
)


def parse_weight(raw: Optional[str]) -> Tuple[Optional[str], Optional[float]]:
    """
    Parse a weight string to a normalized label and gram value.

    Args:
        raw: Raw weight string, e.g., "3.5g", "1 oz", "1/8 oz", "100mg"

    Returns:
        Tuple of (normalized_label, grams):
          - ("3.5g", 3.5)
          - ("1oz", 28.0)
          - ("3.5g", 3.5)  for "1/8 oz"
          - ("100mg", 0.1)
          - (None, None) if unparseable or None input
    """
    if not raw or not raw.strip():
        return None, None

    text = raw.strip()

    # Try fractional ounces first (e.g., "1/8 oz")
    match = _FRACTION_UNIT_PATTERN.search(text)
    if match:
        numerator = float(match.group(1))
        denominator = float(match.group(2))
        if denominator != 0:
            oz_value = numerator / denominator
            grams = oz_value * 28.0
            return _format_grams(grams), round(grams, 3)

    # Try named fractions (e.g., "eighth", "quarter")
    match = _NAMED_FRACTION_PATTERN.search(text)
    if match:
        name = match.group(1).lower()
        grams = _FRACTION_NAMES[name]
        return _format_grams(grams), grams

    # Try numeric + unit (e.g., "3.5g", "1 oz", "100mg")
    match = _NUMERIC_UNIT_PATTERN.search(text)
    if match:
        value = float(match.group(1))
        unit = match.group(2).lower()
        multiplier = _UNIT_TO_GRAMS.get(unit, 1.0)
        grams = value * multiplier
        return _format_label(value, unit), round(grams, 3)

    return None, None


def extract_weight_from_name(product_name: str) -> Tuple[str, Optional[str], Optional[float]]:
    """
    Extract weight from a product name and return the cleaned name.

    Args:
        product_name: Full product name, e.g., "Blue Dream 3.5g"

    Returns:
        Tuple of (clean_name, weight_label, weight_grams):
          - ("Blue Dream", "3.5g", 3.5)
          - ("Blue Dream", None, None) if no weight found
    """
    if not product_name:
        return product_name, None, None

    # Try to find and strip weight in parentheses (e.g., "Blue Dream (3.5g)")
    paren_weight = re.compile(
        r'\s*\((\d+(?:\.\d+)?\s*(?:g|gram|grams|oz|ounce|mg|milligram|milligrams|ml))\)\s*$',
        re.IGNORECASE
    )

    match = paren_weight.search(product_name)
    if match:
        weight_str = match.group(1)
        clean_name = product_name[:match.start()].strip()
        label, grams = parse_weight(weight_str)
        if label and clean_name:
            return clean_name, label, grams

    # Try to find and strip weight from end of name
    # Pattern: name followed by weight at the end
    weight_suffix = re.compile(
        r'\s+'                              # whitespace separator
        r'(\d+(?:\.\d+)?\s*'               # number
        r'(?:g|gram|grams|oz|ounce|mg|milligram|milligrams))\s*$',  # unit at end
        re.IGNORECASE
    )

    match = weight_suffix.search(product_name)
    if match:
        weight_str = match.group(1)
        clean_name = product_name[:match.start()].strip()
        label, grams = parse_weight(weight_str)
        if label and clean_name:
            return clean_name, label, grams

    # Try fractional ounce suffix  (e.g., "Blue Dream 1/8 oz")
    fraction_suffix = re.compile(
        r'\s+(\d+\s*/\s*\d+\s*(?:oz|ounce))\s*$',
        re.IGNORECASE
    )

    match = fraction_suffix.search(product_name)
    if match:
        weight_str = match.group(1)
        clean_name = product_name[:match.start()].strip()
        label, grams = parse_weight(weight_str)
        if label and clean_name:
            return clean_name, label, grams

    return product_name, None, None


def same_strength(a: Optional[float], b: Optional[float]) -> bool:
    """Whether two strengths can be batches of the same product."""
    return bool(a and b) and abs(a - b) <= _STRENGTH_TOLERANCE * max(a, b)


def package_strength(
    name: str, raw_weight: Optional[str], piece_strength: Optional[str]
) -> Optional[str]:
    """
    State the strength of an edible in mg for the whole package.

    Args:
        name: Product name, which holds the number of pieces
        raw_weight: Strength reported by the store, e.g. "10mg" or "0.1g"
        piece_strength: Where the store gives mg per piece, see BaseScraper

    Returns:
        Strength of the package, e.g. "100mg". Unchanged when it is not a strength
        in mg or g, or the number of pieces is needed but not stated.
    """
    stated = _STRENGTH.match(raw_weight or "")
    count = piece_count(name)
    if stated:
        mg = float(stated.group(1)) * (1000 if stated.group(2).lower() == "g" else 1)
        if piece_strength == "weight" and count:
            mg *= count
    elif piece_strength == "name" and count and parse_weight(raw_weight)[1] is None:
        mg = _piece_mg_in_name(name)
        if not mg:
            return raw_weight
        mg *= count
    else:
        return raw_weight
    if not 0 < mg < 5000:  # Heavier is the weight of the package itself
        return raw_weight
    return f"{round(mg, 0 if mg >= 10 else 1):g}mg"


def _piece_mg_in_name(name: str) -> Optional[float]:
    """The THC per piece in a name, or its only amount if that is not of something else."""
    thc = _THC_IN_NAME.search(name)
    if thc:
        return float(thc.group(1) or thc.group(2))
    amounts = _MG_IN_NAME.findall(name)
    if len(amounts) != 1 or ("cbd" in name.lower() and "thc" not in name.lower()):
        return None
    return float(amounts[0])


def split_package_size(name: str, raw_weight: Optional[str]) -> Tuple[str, Optional[str]]:
    """
    Take the package size out of the name of a product sold by weight.

    Stores write it anywhere in the name ("Betty Flower 28g OG KUSH"), and it is
    right more often than their separate weight field, so it wins over that field.

    Args:
        name: Product name
        raw_weight: Weight reported next to the name, if any

    Returns:
        Tuple of (name without the size, weight to use). Both are unchanged when
        the name states no size, or it is unclear what the size refers to.
    """
    sizes = list(_SIZE_IN_NAME.finditer(name or ""))
    if len(sizes) != 1 or _UNCLEAR_SIZE.search(name):
        return name, raw_weight

    size = sizes[0]
    if size.group("unit").lower() == "mg":
        # Can be a potency, unless the reported weight says the same
        _, stated = parse_weight(size.group())
        _, reported = parse_weight(raw_weight)
        if reported is None or not math.isclose(stated, reported, rel_tol=0.01):
            return name, raw_weight

    rest = f"{name[:size.start()]} {name[size.end():]}"
    rest = _EMPTY_BRACKETS.sub(" ", rest)
    rest = re.sub(r"\s+", " ", rest).strip()
    rest = _REPEATED_SEPARATORS.sub(r"\1", rest).strip(" |–—-")
    if not re.search(r"[^\W\d_]{2}", rest):
        return name, raw_weight
    return rest, size.group()


def _format_label(value: float, unit: str) -> str:
    """Format a clean label like '3.5g', '1oz', '100mg'."""
    unit_lower = unit.lower()

    # Normalize unit names to short form
    if unit_lower in ("gram", "grams", "gm", "gms"):
        short_unit = "g"
    elif unit_lower in ("ounce", "ounces"):
        short_unit = "oz"
    elif unit_lower in ("milligram", "milligrams"):
        short_unit = "mg"
    elif unit_lower in ("lb", "lbs"):
        short_unit = "lb"
    else:
        short_unit = unit_lower

    # Format number: drop trailing .0
    if value == int(value):
        return f"{int(value)}{short_unit}"
    return f"{value}{short_unit}"


def _format_grams(grams: float) -> str:
    """Format a gram value into the most natural label."""
    # Common cannabis sizes mapped to conventional labels
    common_sizes = {
        0.5: "0.5g",
        1.0: "1g",
        2.0: "2g",
        3.5: "3.5g",
        7.0: "7g",
        14.0: "14g",
        28.0: "1oz",
    }

    rounded = round(grams, 1)
    if rounded in common_sizes:
        return common_sizes[rounded]

    # Fall back to grams
    if grams == int(grams):
        return f"{int(grams)}g"
    return f"{grams}g"
