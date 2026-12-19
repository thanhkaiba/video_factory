"""JSON a model wrote by hand, mended (llm._mend) - #134, 2026-12-19: a Polish review quoting „Pociąg o 2:17" with a
plain closing quote broke the JSON and the whole review (and its fixes) was skipped."""
from tests import isolate

isolate.data("vf_llm_mend_test_")

import unittest  # noqa: E402

from app import llm  # noqa: E402

SCHEMA = {"type": "object", "properties": {"verdict": {"type": "string"}, "score": {"type": "integer"},
                                           "summary": {"type": "string"}, "issues": {"type": "array"}},
          "required": ["verdict", "score", "summary", "issues"]}


class Mend(unittest.TestCase):
    def test_an_unescaped_quote_and_a_raw_line_break_inside_a_text(self):
        text = ('Ocena: {"verdict":"revise","score":6,"summary":"Hook: „Pociąg o 2:17" nie istnieje,\n'
                'Tomasz mówi "tak".","issues":[{"scene":3,"note":"already \\"escaped\\" stays"}]}')
        got = llm._parse(text, SCHEMA, "x")
        self.assertEqual(got["score"], 6)
        self.assertEqual(got["summary"], 'Hook: „Pociąg o 2:17" nie istnieje,\nTomasz mówi "tak".')
        self.assertEqual(got["issues"][0]["note"], 'already "escaped" stays')

    def test_valid_json_is_untouched_and_garbage_still_fails(self):
        self.assertEqual(llm._parse('{"verdict":"ok","score":9,"summary":"a, b: c","issues":[]}', SCHEMA, "x")["summary"], "a, b: c")
        with self.assertRaises(llm.LLMError):
            llm._parse("no json here", SCHEMA, "x")


if __name__ == "__main__":
    unittest.main()
