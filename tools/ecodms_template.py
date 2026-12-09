"""Decode and encode ecoDMS classification templates.

A template is stored in classify01.userdata as the base64 text of a Qt
QDataStream (big-endian). The layout is documented in docs/template-format.md.
Parts whose meaning is unknown are kept as raw bytes or checked against the
constant seen in every sample, so that decoding is lossless and an unknown
variation fails loudly instead of being silently rewritten.
"""

import base64
import struct
from dataclasses import dataclass, field

QSTRING_VARIANT = 10
NULL_STRING = 0xFFFFFFFF
# Separates the parts of a "value comes from a form field" string.
FIELD_SEPARATOR = "�"


class Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def raw(self, size):
        if self.pos + size > len(self.data):
            raise ValueError(f"template ends early at byte {self.pos}")
        chunk = self.data[self.pos : self.pos + size]
        self.pos += size
        return chunk

    def unpack(self, fmt):
        return struct.unpack(">" + fmt, self.raw(struct.calcsize(">" + fmt)))

    def u32(self):
        return self.unpack("I")[0]

    def expect(self, expected, what):
        actual = self.raw(len(expected))
        if actual != expected:
            raise ValueError(f"{what} at byte {self.pos - len(expected)}: expected {expected.hex()}, got {actual.hex()}")

    def qstring(self):
        size = self.u32()
        if size == NULL_STRING:
            return None
        return self.raw(size).decode("utf-16-be")

    def qbytearray(self):
        return self.raw(self.u32())

    def string_variant(self):
        self.expect(struct.pack(">IB", QSTRING_VARIANT, 0), "QVariant header of a QString")
        return self.qstring()


def pack_qstring(text):
    if text is None:
        return struct.pack(">I", NULL_STRING)
    encoded = text.encode("utf-16-be")
    return struct.pack(">I", len(encoded)) + encoded


def pack_string_variant(text):
    return struct.pack(">IB", QSTRING_VARIANT, 0) + pack_qstring(text)


@dataclass
class FormField:
    """A box on page 1 whose OCR text fills a classification value."""

    kind: int  # 8 = date, 12 = custom text attribute
    name: str  # "Datum" or the custom attribute's name
    # Size and position in page-image pixels, see docs/template-format.md.
    width: float
    height: float
    x: float
    y: float
    field_id: str  # "{uuid}", referenced from the template's value strings
    date_format: str | None = None
    unknown_start: bytes = bytes(20)
    color: bytes = bytes.fromhex("01ffff6969c6c667670000")  # QColor
    options: bytes = bytes(5)  # 00 00 00 01 01 on the date field
    flags: bytes = b"\x00\x01"
    unknown_end: bytes = bytes(8)

    @classmethod
    def read(cls, reader):
        kind = reader.u32()
        name = reader.qstring()
        unknown_start = reader.raw(20)
        width, height, x, y = reader.unpack("4d")
        color = reader.raw(11)
        options = reader.raw(5)
        date_format = reader.qstring()
        flags = reader.raw(2)
        unknown_end = reader.raw(8)
        reader.expect(pack_qstring(None), "null string before the field id")
        field_id = reader.qstring()
        return cls(kind, name, width, height, x, y, field_id, date_format, unknown_start, color, options, flags, unknown_end)

    def pack(self):
        payload = (
            struct.pack(">I", self.kind)
            + pack_qstring(self.name)
            + self.unknown_start
            + struct.pack(">4d", self.width, self.height, self.x, self.y)
            + self.color
            + self.options
            + pack_qstring(self.date_format)
            + self.flags
            + self.unknown_end
            + pack_qstring(None)
            + pack_qstring(self.field_id)
        )
        return struct.pack(">I", len(payload)) + payload


@dataclass
class Template:
    # One value per classification column, then one per custom attribute (in
    # dynattribute.id order). See docs/template-format.md for the known slots.
    values: list[str]
    roles: list[str]
    flags: bytes  # one byte per slot, meaning unknown
    keywords: str  # each keyword ends with a newline; all must appear in the OCR text
    page: str = "1"
    fields: list[FormField] = field(default_factory=list)

    @classmethod
    def decode(cls, data):
        reader = Reader(data)
        head_size = reader.u32()
        head_end = reader.pos + head_size
        reader.expect(b"\x00\x00", "header")
        values = [reader.string_variant() for _ in range(reader.u32())]
        reader.expect(bytes(4), "separator after the values")
        roles = [reader.string_variant() for _ in range(reader.u32())]
        flags = reader.raw(reader.u32())
        if reader.pos != head_end:
            raise ValueError(f"head is {head_size} bytes long, but its content ends at {reader.pos - 4}")
        keywords = reader.qbytearray().decode("utf-8")
        reader.expect(struct.pack(">II", 1, 0), "separator before the form fields")
        form_end = reader.u32() + reader.pos
        page = reader.qstring()
        fields = []
        while reader.pos < form_end:
            size = reader.u32()
            field_end = reader.pos + size
            fields.append(FormField.read(reader))
            if reader.pos != field_end:
                raise ValueError(f"form field is {size} bytes long, but its content ends at {reader.pos - 4}")
        if reader.pos != form_end:
            raise ValueError("form fields overrun their block")
        reader.expect(pack_qstring(None) + struct.pack(">IH", 1, 0), "trailer")
        if reader.pos != len(data):
            raise ValueError(f"{len(data) - reader.pos} unexpected bytes after the trailer")
        return cls(values, roles, flags, keywords, page, fields)

    def encode(self):
        head = (
            b"\x00\x00"
            + struct.pack(">I", len(self.values))
            + b"".join(pack_string_variant(value) for value in self.values)
            + bytes(4)
            + struct.pack(">I", len(self.roles))
            + b"".join(pack_string_variant(role) for role in self.roles)
            + struct.pack(">I", len(self.flags))
            + self.flags
        )
        keywords = self.keywords.encode("utf-8")
        form = pack_qstring(self.page) + b"".join(form_field.pack() for form_field in self.fields)
        return (
            struct.pack(">I", len(head))
            + head
            + struct.pack(">I", len(keywords))
            + keywords
            + struct.pack(">II", 1, 0)
            + struct.pack(">I", len(form))
            + form
            + pack_qstring(None)
            + struct.pack(">IH", 1, 0)
        )


def decode_stored(stored):
    """Decode the userdata.data bytes (base64 text of the QDataStream)."""
    return Template.decode(base64.b64decode(stored))


def encode_stored(template):
    return base64.b64encode(template.encode())


def form_field_value(field_id):
    """Value string that tells the server to fill a slot from a form field."""
    return FIELD_SEPARATOR.join(["rAttribute", field_id, "OCR", "OCR", ""])
