import tempfile
import unittest
from pathlib import Path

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

    def test_folder_value_must_be_a_string(self):
        columns = {**COLUMNS, "folder": "folder", "mainfolder": "mainfolder"}
        for name in ("folder", "mainfolder"):
            case = {"pdf": "a.pdf", "expect": {name: 1}}
            self.assertEqual(test_templates.validate_case(case, columns), [f"{name!r}: expected value must be a string"])

    def test_case_must_be_an_object(self):
        self.assertEqual(test_templates.validate_case("a.pdf", COLUMNS), ["a case must be a JSON object"])

    def test_row_count_must_match_expectation_list(self):
        case = {"pdf": "a.pdf", "rows": 2, "expect": [{"Betrag": "any"}]}
        self.assertEqual(len(test_templates.validate_case(case, COLUMNS)), 1)


class LoadCasesTest(unittest.TestCase):
    def test_bad_files_give_messages(self):
        with tempfile.TemporaryDirectory() as directory:
            not_json = Path(directory, "a.json")
            not_json.write_text("{")
            not_list = Path(directory, "b.json")
            not_list.write_text("{}")
            missing_pdf = Path(directory, "c.json")
            missing_pdf.write_text('[{"pdf": "x.pdf", "expect": {}}, 5]')
            cases, errors = test_templates.load_cases([not_json, not_list, missing_pdf], COLUMNS)
        self.assertEqual(cases, [])
        self.assertEqual(len(errors), 4, errors)
        self.assertIn("c.json case 1: x.pdf not found", errors)
        self.assertIn("c.json case 2: a case must be a JSON object", errors)


class CompareTest(unittest.TestCase):
    ROW = {"bemerkung": "Invoice", "cdate": "2020-01-31", "dyn_0_1": "12,50", "dyn_0_2": None}

    def test_exact_any_and_empty(self):
        expect = {"bemerkung": "Invoice", "Betrag": "any", "Zeitraum": "empty", "cdate": "2020-01-31"}
        results = test_templates.compare(expect, self.ROW, COLUMNS)
        self.assertTrue(all(ok for *_, ok in results), results)

    def test_datum_means_cdate(self):
        results = test_templates.compare({"Datum": "2020-01-31"}, self.ROW, {**COLUMNS, "Datum": "wrong"})
        self.assertEqual(results, [("Datum", "2020-01-31", "2020-01-31", True)])

    def test_folder_names_become_oids(self):
        lookup = {"Fortum": "1.2", "Electricity": "1"}.get
        expect = {"folder": "Fortum", "mainfolder": "Electricity", "docart": "Fortum", "Betrag": "any"}
        self.assertEqual(
            test_templates.resolve_folder_names(expect, lookup),
            {"folder": "1.2", "mainfolder": "1", "docart": "Fortum", "Betrag": "any"},
        )
        self.assertEqual(test_templates.resolve_folder_names({"folder": "1.2"}, lookup), {"folder": "1.2"})
        with self.assertRaises(ValueError):
            test_templates.resolve_folder_names({"folder": "Nowhere"}, lookup)

    def test_mismatches(self):
        expect = {"bemerkung": "Other", "Betrag": "empty", "Zeitraum": "any"}
        results = test_templates.compare(expect, self.ROW, COLUMNS)
        self.assertEqual([ok for *_, ok in results], [False, False, False])


if __name__ == "__main__":
    unittest.main()
