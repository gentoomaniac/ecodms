import base64
import json
import unittest
from pathlib import Path

import create_template
import ecodms_template
import reencode_templates

TEMPLATES = Path(__file__).parent / "templates"
GOTA = Path(__file__).parent / "testdata" / "gota-template.b64"


class RoundTripTest(unittest.TestCase):
    def test_gota_template_round_trips(self):
        stored = GOTA.read_bytes().strip()
        template = ecodms_template.decode_stored(stored)
        self.assertEqual(ecodms_template.encode_stored(template), stored)

    def test_gota_template_content(self):
        template = ecodms_template.decode_stored(GOTA.read_bytes().strip())
        self.assertEqual(template.keywords, "Göta Energi AB\nFAKTURA\n")
        self.assertEqual(template.roles, ["r_ecodms"])
        self.assertEqual([f.name for f in template.fields], ["Datum", "test Text"])
        self.assertEqual(template.fields[0].date_format, "yyyy-MM-dd")
        self.assertEqual(len(template.values), 9)
        self.assertEqual(len(template.flags), 13)

    def test_built_template_round_trips(self):
        spec = json.loads((TEMPLATES / "gota.json").read_text())
        attributes = ["Amount", *spec["attributes"]]
        template = create_template.build_template(spec, attributes, "1.1")
        self.assertEqual(ecodms_template.Template.decode(template.encode()), template)
        self.assertEqual(len(template.values), 7 + len(attributes))
        self.assertEqual(len(template.flags), 11 + len(attributes))

    def test_every_spec_is_valid_and_builds(self):
        for path in TEMPLATES.glob("*.json"):
            spec = json.loads(path.read_text())
            with self.subTest(spec=path.name):
                self.assertEqual(create_template.spec_errors(spec), [])
                template = create_template.build_template(spec, list(spec["attributes"]), "1.2")
                boxes = [source for source in spec["attributes"].values() if "box" in source]
                self.assertEqual(len(template.fields), len(boxes) + ("date" in spec))

    def test_broken_spec_is_reported(self):
        spec = {
            "name": "Broken",
            "remark": "x",
            "date": {"box": [1, 2, 3]},
            "attributes": {"A": {"box": [1, 2, 3, 4], "fixed": "x"}, "B": {"box": [1, 2, "3", 4]}, "C": {}},
        }
        errors = create_template.spec_errors(spec)
        self.assertIn('missing "keywords"', errors)
        self.assertIn('missing "folder"', errors)
        self.assertEqual(len(errors), 6, errors)

    def test_old_template_is_padded_to_new_attributes(self):
        template = ecodms_template.decode_stored(GOTA.read_bytes().strip())
        self.assertEqual(reencode_templates.missing_slots(template, 5), 3)
        reencode_templates.pad_to_attributes(template, 5)
        self.assertEqual(len(template.values), 12)
        self.assertEqual(len(template.flags), 16)
        self.assertEqual(template.values[8], "Attribute\ufffd{bf22be52-a9ba-4211-b410-9c132eba5084}\ufffdOCR\ufffdOCR\ufffd")
        self.assertEqual(reencode_templates.missing_slots(template, 5), 0)

    def test_template_with_too_many_slots_is_detected(self):
        template = ecodms_template.decode_stored(GOTA.read_bytes().strip())
        self.assertLess(reencode_templates.missing_slots(template, 1), 0)

    def test_trailing_garbage_is_rejected(self):
        data = base64.b64decode(GOTA.read_bytes()) + b"\0"
        with self.assertRaises(ValueError):
            ecodms_template.Template.decode(data)


if __name__ == "__main__":
    unittest.main()
