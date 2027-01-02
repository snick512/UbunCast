"""Small, DTD-free XML responses; mirrored in the standalone Relay package."""

from xml.etree import ElementTree as ET


class RestrictedTree(ET.TreeBuilder):
    def __init__(self):
        super().__init__()
        self.depth = self.elements = 0

    def doctype(self, name, public_id, system_id):
        # Parser callbacks work for UTF-16 as well as UTF-8, unlike byte searches.
        raise ET.ParseError("DTD declarations are not permitted.")

    def start(self, tag, attributes):
        self.depth += 1
        self.elements += 1
        if self.depth > 32 or self.elements > 4096:
            raise ET.ParseError("XML response exceeds its structural limits.")
        return super().start(tag, attributes)

    def end(self, tag):
        element = super().end(tag)
        self.depth -= 1
        return element


def parse_xml(data, max_bytes=32768):
    if not isinstance(data, (str, bytes)) or len(data.encode("utf-8") if isinstance(data, str) else data) > max_bytes:
        raise ET.ParseError("XML response exceeds its byte limit.")
    parser = ET.XMLParser(target=RestrictedTree())  # nosec B314 -- DTDs and tree/byte budgets are enforced above.
    try:
        parser.feed(data)
        return parser.close()
    except (ValueError, LookupError):
        raise ET.ParseError("Unsupported XML response encoding.") from None
