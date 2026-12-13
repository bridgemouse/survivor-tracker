import time
from pathlib import Path

from survivor_tracker import bio

FIX = Path(__file__).parent / "fixtures"

SAMPLE = """{{Contestant
| birthdate = {{Birth date and age|1990|5|17}}
| season = {{S2|1}}
}}
'''Alice''' is a contestant from {{S|1}}.<ref>cite</ref>

==Profile==
Profile text.
==Survivor==
===One===
One text.
====Deep====
Deep text.
==Trivia==
* Item A
==References==
<references />
"""


def titles_and_seasons(items):
    return [(i["title"], i["season"]) for i in items]


def test_parse_birthdate_variants():
    assert bio.parse_birthdate("{{Contestant\n| birthdate = {{Birth date and age|1974|7|30|mf=yes}}\n}}") == "1974-07-30"
    assert bio.parse_birthdate("{{Contestant\n| birthdate = {{Birth date|df=yes|1990|5|17}}\n}}") == "1990-05-17"
    assert bio.parse_birthdate("{{Contestant\n| hometown = x\n}}") is None
    assert bio.parse_birthdate("{{Contestant\n| birthdate = {{Birth date|1990|13|1}}\n}}") is None
    assert bio.parse_birthdate("no infobox") is None


def test_split_sections_levels_and_lead():
    split = bio.split_sections(SAMPLE)
    assert [(s["level"], s["title"]) for s in split["sections"]] == [
        (2, "Profile"), (2, "Survivor"), (3, "One"), (2, "Trivia"), (2, "References")]
    assert "contestant" in split["lead"] and "birthdate" not in split["lead"]
    one = next(s for s in split["sections"] if s["title"] == "One")
    assert "====Deep====" in one["body"] and "Deep text." in one["body"]


def test_clean_text_flattens_markup():
    raw = ("[[File:x.jpg|thumb|A [[cap]] tion]]Text with [[Page|label]] and ''italic'' and '''bold'''."
           "<ref name=a>cite</ref> {{Main|X}}\n\n* one\n* two [https://x.test link]\n\n====Deep====\nMore &amp; more")
    out = bio.clean_text(raw)
    assert out["paragraphs"] == ["Text with label and italic and bold.", "Deep", "More & more"]
    assert out["items"] == ["one", "two link"]


def test_clean_text_season_templates():
    raw = "From {{S|18}} and {{S2|41}} and {{S|2022au}} and {{dab|Survivor|U.S.}}."
    out = bio.clean_text(raw, {18: "Tocantins", 41: "Season 41"})
    assert out["paragraphs"] == ["From Survivor: Tocantins and Survivor 41 and another season and Survivor."]


def test_clean_text_drops_cbs_header_lines():
    raw = "''Retrieved from CBS.com''\n\nAlice (30)<br />\nHometown: Town<br />\nOccupation: Chef\n\nShe loves hiking.\n"
    assert bio.clean_text(raw)["paragraphs"] == ["She loves hiking."]


def test_match_season():
    seasons = [{"number": 1, "title": "One"}, {"number": 20, "title": "Heroes vs. Villains"}]
    assert bio.match_season("One", seasons) == 1
    assert bio.match_season("Survivor: One", seasons) == 1
    assert bio.match_season("Heroes vs Villains", seasons) == 20
    assert bio.match_season("Mystery", seasons) is None
    assert bio.match_season("", seasons) is None


def test_classify_single_season_with_subsection():
    items = bio.classify(bio.split_sections(SAMPLE), [{"number": 1, "title": "One"}])
    assert titles_and_seasons(items) == [
        (None, None), ("Profile", None), ("Survivor", None), ("One", 1), ("Trivia", None)]


def test_classify_survivor_without_children_binds_only_for_single_season():
    text = "lead\n==Survivor==\nnarrative\n"
    one = bio.classify(bio.split_sections(text), [{"number": 1, "title": "One"}])
    assert titles_and_seasons(one) == [(None, None), ("Survivor", 1)]
    two = bio.classify(bio.split_sections(text), [{"number": 1, "title": "One"}, {"number": 2, "title": "Two"}])
    assert titles_and_seasons(two) == [(None, None), ("Survivor", None)]


def test_classify_unmatched_subsection_is_general():
    text = "==Survivor==\n===One===\na\n===Mystery===\nb\n"
    items = bio.classify(bio.split_sections(text), [{"number": 1, "title": "One"}])
    assert titles_and_seasons(items) == [("Survivor", None), ("One", 1), ("Mystery", None)]


def test_classify_profile_tabs_are_season_bound():
    text = "==Profile==\n{|\n| <tabber>One=\nTxt one\n|-|Two=\nTxt two\n</tabber>\n|}\n"
    both = bio.classify(bio.split_sections(text), [{"number": 1, "title": "One"}, {"number": 2, "title": "Two"}])
    assert titles_and_seasons(both) == [("Profile: One", 1), ("Profile: Two", 2)]
    assert "Txt one" in both[0]["raw"] and "Txt two" in both[1]["raw"]
    only_one = bio.classify(bio.split_sections(text), [{"number": 1, "title": "One"}])
    assert titles_and_seasons(only_one) == [("Profile: One", 1), ("Profile: Two", None)]


def test_classify_drops_reference_like_sections():
    text = "==Trivia==\nx\n==References==\n<references />\n==External links==\ny\n"
    assert [i["title"] for i in bio.classify(bio.split_sections(text), [])] == ["Trivia"]


def test_transclusions_expand_to_survivor_narrative_only():
    page = "==Survivor==\n===One===\n{{:Alice/One}}\n"
    assert bio.transcluded_titles(page) == ["Alice/One"]
    sub = ("==Profile==\nduplicate profile\n==Survivor==\nSUB-NARRATIVE\n===Tribal===\nSUB-TRIBAL\n"
           "==References==\n<references />\n")
    expanded = bio.expand_transclusions(page, {"Alice/One": sub})
    assert "SUB-NARRATIVE" in expanded and "SUB-TRIBAL" in expanded and "=====Tribal=====" in expanded
    assert "duplicate profile" not in expanded and "references" not in expanded.lower()
    split = bio.split_sections(expanded)
    assert [(s["level"], s["title"]) for s in split["sections"]] == [(2, "Survivor"), (3, "One")]
    assert bio.expand_transclusions(page, {}) .count("SUB-") == 0


def test_fixture_single_season_structure():
    text = (FIX / "castaway_single.wiki").read_text()
    assert bio.parse_birthdate(text) == "1981-10-27"
    items = bio.classify(bio.split_sections(text), [{"number": 3, "title": "Sample Cove"}])
    assert titles_and_seasons(items) == [
        (None, None), ("Profile", None), ("Survivor", 3), ("Post-Survivor", None), ("Trivia", None)]
    lead = bio.clean_text(items[0]["raw"], {3: "Sample Cove"})["paragraphs"][0]
    assert lead.startswith("Rowan Vale is a contestant from Survivor: Sample Cove")


def test_fixture_returnee_structure():
    text = (FIX / "castaway_returnee.wiki").read_text()
    assert bio.parse_birthdate(text) == "1974-07-30"
    assert bio.transcluded_titles(text) == ["Sky Marlowe/First Run"]
    seasons = [{"number": 7, "title": "First Run"}, {"number": 20, "title": "Second Run"},
               {"number": 40, "title": "Third Run"}]
    got = {i["title"]: i["season"] for i in bio.classify(bio.split_sections(text), seasons)}
    for title, season in [("Profile: First Run", 7), ("Profile: Second Run", 20), ("Profile: Third Run", 40),
                          ("Profile: Mentor Run", None), ("Profile: Spin Off (AU)", None),
                          ("First Run", 7), ("Second Run", 20), ("Third Run", 40), ("Spin Off (AU)", None)]:
        assert got[title] == season, title


def seasons12():
    return [{"number": 1, "title": "One"}, {"number": 2, "title": "Two"}]


def test_match_season_ambiguous_titles_return_none():
    seasons = [{"number": 1, "title": "Island"}, {"number": 2, "title": "Island!"}, {"number": 3, "title": "Other"}]
    assert bio.match_season("Island", seasons) is None
    assert bio.match_season("Island!", seasons) is None
    assert bio.match_season("Other", seasons) == 3


def test_heading_followed_by_comment_starts_its_own_section():
    text = "==Survivor==\n===One===\nSURV-ONE\n==Post-Survivor== <!-- c -->\nPOST-MARK\n"
    items = bio.classify(bio.split_sections(text), seasons12())
    assert titles_and_seasons(items) == [("Survivor", None), ("One", 1), ("Post-Survivor", None)]
    assert "POST-MARK" not in bio.clean_text(items[1]["raw"])["paragraphs"][0]
    assert "POST-MARK" in items[2]["raw"]


def test_heading_followed_by_ref_starts_its_own_section():
    text = "==Survivor==\n===One===\nSURV-ONE\n==Post-Survivor==<ref>x</ref>\nPOST-MARK\n"
    items = bio.classify(bio.split_sections(text), seasons12())
    assert titles_and_seasons(items) == [("Survivor", None), ("One", 1), ("Post-Survivor", None)]
    assert "POST-MARK" not in str(bio.clean_text(items[1]["raw"]))


def test_mismatched_heading_markers_still_split():
    text = "==Survivor==\n===One===\nSURV-ONE\n===Two==\nTWO-MARK\n"
    items = bio.classify(bio.split_sections(text), seasons12())
    assert titles_and_seasons(items) == [("Survivor", None), ("One", 1), ("Two", None)]
    assert "TWO-MARK" not in str(bio.clean_text(items[1]["raw"]))


def pipeline(text):
    split = bio.split_sections(text)
    for item in bio.classify(split, seasons12()):
        bio.clean_text(item["raw"], {1: "One"}, mask_titles=["Two"])


def timed(text):
    start = time.perf_counter()
    pipeline("==Survivor==\n===One===\n" + text)
    assert time.perf_counter() - start < 1.0


def test_pathological_heading_line_is_fast():
    timed("==" + " " * 5000 + "\n")
    timed("== " + " " * 5000 + "x\n")
    timed("=" + " " * 5000 + "a b" * 2000)


def test_pathological_unclosed_markup_is_fast():
    timed("<ref name=a" * 20000)
    timed("<ref>" * 20000)
    timed("<!--" * 20000)
    timed("{|" * 20000)
    timed("<tabber>" * 20000)
    timed("[[" * 20000)
    timed("[http://x " * 20000)


def test_pathological_nested_templates_are_fast():
    timed("{{" * 5000)
    timed("{{" * 5000 + "}}" * 5000)


def test_unclosed_openers_drop_only_the_opener():
    assert bio.clean_text("keep <!-- unclosed tail")["paragraphs"] == ["keep unclosed tail"]
    assert bio.clean_text("a <ref>b")["paragraphs"] == ["a b"]
    assert bio.clean_text("a <ref>b</ref> c <references/> d")["paragraphs"] == ["a c d"]
    assert bio.clean_text("a <references> b")["paragraphs"] == ["a b"]
    assert bio.clean_text("a <!-- x --> b {| t |} c")["paragraphs"] == ["a b c"]


def test_references_tag_is_not_eaten_by_the_ref_rule():
    assert bio.clean_text("a <ref name=x>gone</ref> b <references>gone2</references> c")["paragraphs"] == ["a b c"]


def test_input_is_capped_at_max_chars():
    text = "a" * bio.MAX_CHARS + "\n==Late==\nLATE-MARK\n"
    assert "LATE-MARK" not in str(bio.split_sections(text))
    assert "LATE-MARK" not in str(bio.clean_text("a" * bio.MAX_CHARS + " LATE-MARK"))


def test_mask_titles_replaces_prefixed_names_only():
    out = bio.clean_text("See Survivor: Two, SURVIVOR 12: two and Thailand.", mask_titles=["Two", "Thailand"])
    assert out["paragraphs"] == ["See another season, another season and Thailand."]


def test_mask_titles_prefers_the_longest_title():
    out = bio.clean_text("Survivor: Island of the Idols", mask_titles=["Island", "Island of the Idols"])
    assert out["paragraphs"] == ["another season"]
