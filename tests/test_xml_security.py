"""Bounded XML confirmations, including non-UTF-8 entity declarations."""

from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

from ubuncast.config import DEFAULTS
from ubuncast.media.metadata import MetadataError, send_title
from ubuncast.xml_security import parse_xml


class XMLBoundaryTests(unittest.TestCase):
    def test_ordinary_xml_and_unicode_remain_supported(self):
        xml = '<iceresponse><message>Réussi</message><return>1</return></iceresponse>'
        for data in (xml, xml.encode(), ('<?xml version="1.0" encoding="UTF-16"?>'+xml).encode('utf-16')):
            with self.subTest(type=type(data)):
                self.assertEqual(parse_xml(data).findtext('return'), '1')

    def test_utf8_utf16_and_external_dtd_declarations_are_rejected(self):
        for encoding in ('utf-8', 'utf-16', 'utf-16-le', 'utf-16-be'):
            for dtd in ('<!DOCTYPE root [<!ENTITY value "fixture">]>', '<!DOCTYPE root SYSTEM "file:///unavailable-fixture">'):
                document = f'<?xml version="1.0" encoding="{encoding}"?>{dtd}<root>value</root>'
                with self.subTest(encoding=encoding, dtd=dtd), self.assertRaises(ET.ParseError):
                    parse_xml(document.encode(encoding))

    def test_byte_depth_and_element_budgets_are_enforced(self):
        for data in (b'<root>'+b'x'*32768+b'</root>', b'<a>'*33+b'</a>'*33,
                     b'<root>'+b'<x/>'*4096+b'</root>', None):
            with self.subTest(size=len(data) if data else 0), self.assertRaises(ET.ParseError):
                parse_xml(data)

    def test_icecast_rejects_encoded_dtd_instead_of_confirming_an_entity(self):
        profile = {**DEFAULTS['icecast'], 'host': 'fixture.invalid', 'password': 'fixture-only'}
        data = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE iceresponse [<!ENTITY ok "1">]><iceresponse><return>&ok;</return></iceresponse>'.encode('utf-16')
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = data
        with patch('ubuncast.media.metadata.build_opener') as opener:
            opener.return_value.open.return_value = response
            with self.assertRaises(MetadataError):
                send_title(profile, 'Fixture title')

    def test_standalone_relay_uses_identical_guard(self):
        root = Path(__file__).parents[1]
        self.assertEqual((root/'ubuncast/xml_security.py').read_bytes(), (root/'ubuncast-relay/relay/xml_security.py').read_bytes())


if __name__ == '__main__':
    unittest.main()
