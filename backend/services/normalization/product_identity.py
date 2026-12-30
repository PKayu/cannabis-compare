"""
Decides whether two product names can describe the same product.

Fuzzy scores compare whole names, so names that share a lot of wording score
high even when the strain differs: "DF Flower BLACK MAPLE Price" against
"DF Flower BLACK CHERRY Price" is 86% alike. This module sets the shared
wording aside (brand, size, product form) and compares what is left.
"""
import re
from functools import lru_cache
from typing import FrozenSet, List, NamedTuple, Optional, Tuple

from rapidfuzz import fuzz

SAME = "same"            # The distinguishing words agree
INCOMPLETE = "incomplete"  # One name says more than the other
CONFLICT = "conflict"    # Each name says something the other contradicts

# Forms that exclude each other. Two names conflict when both state a form
# from the same group and have none in common.
_FORM_GROUPS: Tuple[Tuple[Tuple[str, str], ...], ...] = (
    (
        ("rosin", r"rosin"),
        ("cured resin", r"cured resin"),
        ("live resin", r"live resin"),
        ("distillate", r"distillate"),
    ),
    (
        ("all-in-one", r"all in one|aio|disposable"),
        ("pod", r"pods?"),
        ("cartridge", r"cartridges?|carts?"),
    ),
    (
        ("badder", r"badder|batter|budder"),
        ("shatter", r"shatter"),
        ("crumble", r"crumble"),
        ("sugar", r"(?:live|cured|resin|rosin) sugar"),
        ("diamonds", r"diamonds?"),
        ("sauce", r"sauce"),
        ("hash", r"hash"),
        ("kief", r"kief"),
    ),
    (
        ("gummy", r"gumm(?:y|ies|iez)"),
        ("tablet", r"tablets?"),
        ("capsule", r"capsules?"),
        ("caramel", r"caramels?"),
        ("chocolate", r"chocolates?"),
        ("lozenge", r"lozenges?|troches?"),
    ),
)
_FORMS = tuple(
    tuple((label, re.compile(rf"\b(?:{pattern})\b")) for label, pattern in group)
    for group in _FORM_GROUPS
)

# Words that never tell two products apart by themselves
_GENERIC_WORDS = frozenset(
    "price flower flowers vape vapes vaporizer conc concentrate concentrates "
    "edible edibles topical topicals tincture tinctures resin live cured cold cure "
    "all in one disposable pen aio indica sativa hybrid indoor craft "
    "a an and of the with x mg g gm ml oz thc "
    "chew chews".split()
)

# Mood labels that some stores print and others leave out ("Awake - Sour Tangie")
_OPTIONAL_WORDS = frozenset(
    "awake calm chill creative doze energize energy harmony pure recovery rest unwind".split()
)

_COUNT = re.compile(r"\b(\d+)\s*(?:ct|pk|packs?|counts?|pcs?|pieces?)\b")
_SIZE = re.compile(
    r"(?<![\w.])\d*\.?\d+\s*(?:milligrams?|grams?|ounces?|mg|gms?|g|ml|oz)(?=thc|cbd|cbn|cbg|\b)"
)
_FRACTION_SIZE = re.compile(r"\b\d+\s*/\s*\d+\s*(?:oz|ounces?)\b")
_WORD = re.compile(r"[a-z]+|\d+(?:\.\d+)?")

# Spelling differences are tolerated only in words long enough to judge
_MIN_FUZZY_LENGTH = 5
_FUZZY_WORD_RATIO = 85


class _Identity(NamedTuple):
    """What a product name says once shared wording is set aside."""

    words: Tuple[str, ...]
    forms: Tuple[FrozenSet[str], ...]
    count: Optional[int]


@lru_cache(maxsize=50_000)
def _identify(name: str, brands: str) -> _Identity:
    """
    Split a product name into distinguishing words, forms and pack size.

    Args:
        name: Product name
        brands: Brand names, dropped where the product name starts with them

    Returns:
        The parts of the name that identify the product
    """
    text = name.lower().replace("’", "'").replace("'", "").replace("-", " ")
    text = re.sub(r"\s+", " ", text)

    count_match = _COUNT.search(text)
    count = int(count_match.group(1)) if count_match else None
    text = _COUNT.sub(" ", text)
    text = _FRACTION_SIZE.sub(" ", text)
    text = _SIZE.sub(" ", text)

    form_text = " ".join(_WORD.findall(text))
    forms = []
    for group in _FORMS:
        found = set()
        for label, pattern in group:
            if pattern.search(form_text):
                found.add(label)
                form_text = pattern.sub(" ", form_text)
        forms.append(frozenset(found))

    words = re.sub(r"\s+", " ", form_text).split()
    brand_words = set(_WORD.findall(brands.lower()))
    if "dragonfly" in brand_words:
        brand_words.add("df")
    if "wholesome" in brand_words:
        brand_words.add("wholesomeco")
    while words and words[0] in brand_words:
        words.pop(0)

    return _Identity(
        tuple(w for w in words if w not in _GENERIC_WORDS), tuple(forms), count
    )


def _same_word(a: str, b: str) -> bool:
    """Whether two words match, allowing for plurals and small misspellings."""
    if a == b:
        return True
    if a[0].isdigit() or b[0].isdigit():
        return a[0].isdigit() and b[0].isdigit() and float(a) == float(b)
    if a.rstrip("s") == b.rstrip("s"):
        return True
    return (
        min(len(a), len(b)) >= _MIN_FUZZY_LENGTH
        and fuzz.ratio(a, b) >= _FUZZY_WORD_RATIO
    )


def _unmatched(words: Tuple[str, ...], others: Tuple[str, ...]) -> Tuple[List[str], List[str]]:
    """Return the words of each name that have no counterpart in the other."""
    remaining = list(others)
    extra = []
    for word in words:
        match = next((o for o in remaining if o == word), None) or next(
            (o for o in remaining if _same_word(word, o)), None
        )
        if match is None:
            extra.append(word)
        else:
            remaining.remove(match)
    return extra, remaining


def same_form(name_a: str, name_b: str) -> bool:
    """
    Whether two names state exactly the same product form and pack size.

    Stricter than compare_identity, which lets a name that leaves the form out
    match one that states it.
    """
    a, b = _identify(name_a or "", ""), _identify(name_b or "", "")
    return a.forms == b.forms and a.count == b.count


def piece_count(name: str) -> Optional[int]:
    """Number of pieces a product name states ("10pk", "20 Count"), if any."""
    return _identify(name or "", "").count


def same_edible(name_a: str, name_b: str, brand: str) -> bool:
    """
    Whether two names of one brand describe the same edible, strength aside.

    Stricter than compare_identity: the extract ("live rosin") and pack size must
    be stated by both or neither, and so must the form if nothing else is stated.
    """
    a, b = _identify(name_a or "", brand), _identify(name_b or "", brand)
    return (
        compare_identity(name_a, brand, name_b, brand) == SAME
        and a.count == b.count
        and a.forms[0] == b.forms[0]
        and (bool(a.words) or a.forms == b.forms)
    )


def compare_identity(name_a: str, brand_a: str, name_b: str, brand_b: str) -> str:
    """
    Compare what two product names say about which product they are.

    Args:
        name_a: First product name
        brand_a: Brand of the first product
        name_b: Second product name
        brand_b: Brand of the second product

    Returns:
        SAME, INCOMPLETE or CONFLICT
    """
    # Both spellings apply to both names, since stores write brands differently
    # ("Pure Plan", "PurePlan") and a name must always match itself.
    brands = f"{brand_a or ''} {brand_b or ''}"
    a = _identify(name_a or "", brands)
    b = _identify(name_b or "", brands)

    if a.count is not None and b.count is not None and a.count != b.count:
        return CONFLICT
    for forms_a, forms_b in zip(a.forms, b.forms):
        if forms_a and forms_b and not forms_a & forms_b:
            return CONFLICT

    extra_a, extra_b = _unmatched(a.words, b.words)
    if "".join(extra_a) == "".join(extra_b):  # "Pine Apple" and "Pineapple"
        return SAME
    if extra_a and extra_b:
        return CONFLICT
    shares_a_word = min(len(a.words) - len(extra_a), len(b.words) - len(extra_b)) > 0
    if shares_a_word and _OPTIONAL_WORDS.issuperset(extra_a + extra_b):
        return SAME
    return INCOMPLETE
