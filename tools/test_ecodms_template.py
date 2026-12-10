import base64
import unittest
from pathlib import Path

import create_template
import ecodms_template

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
        template = create_template.build_template(["Amount", "Kundnummer"], create_template.CUSTOMER_NUMBER_BOX)
        self.assertEqual(ecodms_template.Template.decode(template.encode()), template)
        self.assertEqual(len(template.values), 9)
        self.assertEqual(len(template.flags), 13)

    def test_trailing_garbage_is_rejected(self):
        data = base64.b64decode(GOTA.read_bytes()) + b"\0"
        with self.assertRaises(ValueError):
            ecodms_template.Template.decode(data)


if __name__ == "__main__":
    unittest.main()
