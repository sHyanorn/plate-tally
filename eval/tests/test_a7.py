"""Amendment 7: prompt P4 on Claude Sonnet 5.5, then Claude Opus 5.5. No network and no key."""

from plate_eval import config
from plate_eval.data import sha256

AMENDMENTS = config.AMENDMENTS_FILE  # read before a fixture repoints the paths
PROMPTS = config.PROMPTS_DIR
P3_SHA256 = "70d59181a40625a61891537109f53f9d7331cab8f9b0361dfae08bec1a9eb006"  # amendment 6
SMALL_PORTIONS = (
    "If the plate holds only a small portion, such as a side, a snack or a few bites, give it its "
    "small weight, and add fat only where the food was cooked in it or dressed with it."
)


def amendment_7() -> str:
    text = AMENDMENTS.read_text()
    return text[text.index("## Amendment 7:") :]


def test_p4_is_p3_with_one_line_on_small_portions() -> None:
    p3 = (PROMPTS / "p3.txt").read_bytes()
    p4 = (PROMPTS / "p4.txt").read_bytes()
    assert sha256(p3) == P3_SHA256
    lines = p3.decode().split("\n")
    assert p4.decode().split("\n") == [*lines[:3], SMALL_PORTIONS, *lines[3:]]
    assert (len(p3.decode().strip()), len(p4.decode().strip())) == (521, 697)
    text = amendment_7()
    assert "Its stripped text has 697 characters, 176 more than P3's 521." in text
    assert f"(SHA-256 `{sha256(p4)}`)" in text
    assert f"```\n{p4.decode().strip()}\n```" in text
