import unittest

import test_templates

COLUMNS = {"bemerkung": "bemerkung", "cdate": "cdate", "Betrag": "dyn_0_1", "Zeitraum": "dyn_0_2"}


class ValidateCaseTest(unittest.TestCase):
    def test_valid_case(self):
        case = {"pdf": "a.pdf", "expect": {"bemerkung": "Invoice", "Datum": "2020-01-31", "Betrag": "any"}}
        self.assertEqual(test_templates.validate_case(case, {**COLUMNS, "Datum": "cdate"}), [])

    def test_problems_are_listed(self):
        case = {"expect": {"Unknown": "x", "Betrag": 5}}
        errors = test_templates.validate_case(case, COLUMNS)
        self.assertEqual(errors, ['missing "pdf"'])
        case["pdf"] = "a.pdf"
        errors = test_templates.validate_case(case, COLUMNS)
        self.assertEqual(len(errors), 2, errors)

    def test_row_count_must_match_expectation_list(self):
        case = {"pdf": "a.pdf", "rows": 2, "expect": [{"Betrag": "any"}]}
        self.assertEqual(len(test_templates.validate_case(case, COLUMNS)), 1)


class CompareTest(unittest.TestCase):
    ROW = {"bemerkung": "Invoice", "cdate": "2020-01-31", "dyn_0_1": "12,50", "dyn_0_2": None}

    def test_exact_any_and_empty(self):
        expect = {"bemerkung": "Invoice", "Betrag": "any", "Zeitraum": "empty", "cdate": "2020-01-31"}
        results = test_templates.compare(expect, self.ROW, COLUMNS)
        self.assertTrue(all(ok for *_, ok in results), results)

    def test_mismatches(self):
        expect = {"bemerkung": "Other", "Betrag": "empty", "Zeitraum": "any"}
        results = test_templates.compare(expect, self.ROW, COLUMNS)
        self.assertEqual([ok for *_, ok in results], [False, False, False])


if __name__ == "__main__":
    unittest.main()
