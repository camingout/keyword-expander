import unittest

from keyword_expander.expansion import (
    _normalise_idea,
    _rows,
    clean_phrases,
)


class ExpansionHelpersTests(unittest.TestCase):
    def test_clean_phrases_removes_duplicates_and_whitespace(self):
        self.assertEqual(
            clean_phrases("  мотошкола Київ\nмотошкола київ; категорія A, категорія A "),
            ["мотошкола Київ", "категорія A"],
        )

    def test_rows_reads_upstream_ideas_wrapper(self):
        payload = {"ideas": [{"text": "мотошкола", "avgMonthlySearches": 120}]}
        self.assertEqual(len(_rows(payload)), 1)
        self.assertEqual(_rows(payload)[0]["text"], "мотошкола")

    def test_normalise_idea_converts_bid_micros(self):
        result = _normalise_idea(
            {
                "text": "навчання мотоцикла",
                "avgMonthlySearches": 90,
                "competition": "LOW",
                "lowTopOfPageBidMicros": 500000,
                "highTopOfPageBidMicros": 1500000,
            }
        )
        self.assertEqual(result["Ключове слово"], "навчання мотоцикла")
        self.assertEqual(result["Ставка низька"], 0.5)
        self.assertEqual(result["Ставка висока"], 1.5)


if __name__ == "__main__":
    unittest.main()
