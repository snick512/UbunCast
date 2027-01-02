"""S3 error responses must not parse DTDs, entities or truncated oversized data."""

import io
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError
from xml.etree import ElementTree as ET

from relay.s3 import S3, S3Error
from relay.xml_security import parse_xml


class S3XMLSecurityTests(unittest.TestCase):
    def client(self):
        client = S3({'label':'Fixture','endpoint':'https://fixture.invalid','bucket':'fixture',
                     'prefix':'live','addressing':'path','region':'test','access_key':'fixture',
                     'secret_key':'fixture','session_token':''})
        client.opener = Mock()
        return client

    def test_ordinary_s3_error_code_is_retained(self):
        client = self.client()
        error = HTTPError('https://fixture.invalid',403,'fixture',{},io.BytesIO(b'<Error><Code>AccessDenied</Code></Error>'))
        client.opener.open.side_effect=error
        with self.assertRaisesRegex(S3Error, r'403 \(AccessDenied\)'):
            client.call('GET')
        self.assertTrue(error.fp.closed)

    def test_encoded_dtd_and_oversize_error_body_use_only_the_generic_error(self):
        xml='<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE Error [<!ENTITY code "UntrustedCode">]><Error><Code>&code;</Code></Error>'
        for data in (xml.encode('utf-16'), b'<Error><Code>'+b'x'*8192+b'</Code></Error>'):
            client=self.client()
            client.opener.open.side_effect=HTTPError('https://fixture.invalid',403,'fixture',{},io.BytesIO(data))
            with self.subTest(size=len(data)), self.assertRaisesRegex(S3Error, r'403 \(RequestFailed\)'):
                client.call('GET')

    def test_large_success_response_is_rejected_instead_of_silently_truncated(self):
        client=self.client()
        response=Mock()
        response.__enter__=Mock(return_value=response)
        response.__exit__=Mock(return_value=False)
        response.read.return_value=b'x'*(1024*1024+1)
        client.opener.open.return_value=response
        with self.assertRaisesRegex(S3Error,'byte limit'):
            client.call('GET')

    def test_deep_and_entity_xml_are_rejected(self):
        for data in (b'<a>'*33+b'</a>'*33, b'<!DOCTYPE x [<!ENTITY x "value">]><x>&x;</x>'):
            with self.subTest(data=data[:32]),self.assertRaises(ET.ParseError):
                parse_xml(data)


if __name__=='__main__':
    unittest.main()
