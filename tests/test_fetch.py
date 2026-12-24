import ipaddress
import socket
import unittest
from unittest.mock import Mock, patch
from website_auditor.fetch import (FetchError, Response, normalize_url, public_ip, public_addresses,
                                    destination_for_redirect, fetch, _connection, MAX_BYTES)


class URLSafetyTests(unittest.TestCase):
    def test_normalize_and_encode(self):
        self.assertEqual(normalize_url('HTTPS://Example.COM:443/a/ş'), 'https://example.com/a/%C5%9F')
        self.assertEqual(normalize_url('http://example.com'), 'http://example.com/')

    def test_rejected_url_inputs(self):
        for url in ('file:///etc/passwd','ftp://example.com/','http://localhost/','http://127.0.0.1/',
                    'http://[::1]/','http://169.254.169.254/','http://10.1.2.3/','http://192.168.1.1/',
                    'http://example.local/','https://user:secret@example.com/','https://example.com/a?token=secret',
                    'https://example.com:6443/','https://example.com/a#fragment','https://example.com/ bad',
                    'https://example.com\\evil','https://example.com\n'):
            with self.subTest(url=url), self.assertRaises(FetchError): normalize_url(url)

    def test_public_ip_ranges(self):
        self.assertTrue(public_ip(ipaddress.ip_address('8.8.8.8')))
        self.assertTrue(public_ip(ipaddress.ip_address('2606:4700:4700::1111')))
        for ip in ('100.64.0.1','224.0.0.1','0.0.0.0','::1','::ffff:8.8.8.8','64:ff9b::a00:1','2002:7f00:1::1'):
            with self.subTest(ip=ip): self.assertFalse(public_ip(ipaddress.ip_address(ip)))

    def test_dns_mixed_public_private_rejected(self):
        records=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.8.8',443)),
                 (socket.AF_INET,socket.SOCK_STREAM,6,'',('10.0.0.2',443))]
        with patch('socket.getaddrinfo',return_value=records),self.assertRaises(FetchError):
            public_addresses('example.com',443)

    def test_dns_repeated_public_pinned(self):
        rec=(socket.AF_INET,socket.SOCK_STREAM,6,'',('93.184.216.34',80))
        with patch('socket.getaddrinfo',return_value=[rec,rec]):
            self.assertEqual(public_addresses('example.com',80),['93.184.216.34'])
        with patch('website_auditor.fetch.public_addresses',return_value=['93.184.216.34']), patch('socket.create_connection') as dial:
            c=_connection('http://example.com/',5.0)
            self.assertEqual(c.host,'example.com')
            c._create_connection(('example.com',80),5.0,None)
            dial.assert_called_once_with(('93.184.216.34',80),timeout=5.0,source_address=None)

    def test_redirect_policy(self):
        self.assertEqual(destination_for_redirect('http://example.com/','https://www.example.com/new'),'https://www.example.com/new')
        for loc in ('http://example.com/','https://evil.example/','http://127.0.0.1/','/path?token=no'):
            with self.subTest(loc=loc),self.assertRaises(FetchError):
                destination_for_redirect('https://example.com/',loc)

    def test_rejected_input_not_echoed_or_fetched(self):
        with patch('website_auditor.fetch._connection') as connect:
            r=fetch('https://name:secret@example.com/')
            self.assertEqual(r.url,'[rejected input]'); self.assertIsNotNone(r.error); connect.assert_not_called()


def fake_connection(status=200, content_type='text/html', chunks=(b'<html></html>', b''), headers=None):
    c=Mock(); reply=Mock(); c.getresponse.return_value=reply
    c.sock=Mock(); reply.status=status
    values={'Content-Type':content_type,**(headers or {})}
    reply.getheader.side_effect=lambda key,default=None: values.get(key,default)
    reply.read1.side_effect=chunks
    return c,reply


class FetchBoundTests(unittest.TestCase):
    def test_get_and_no_cookie_or_auth(self):
        conn,_=fake_connection()
        with patch('website_auditor.fetch._connection',return_value=conn):
            r=fetch('https://example.com/page')
        self.assertTrue(r.ok); self.assertEqual(r.body,b'<html></html>')
        args,kwargs=conn.request.call_args
        self.assertEqual(args,('GET','/page'))
        self.assertNotIn('Cookie',kwargs['headers']); self.assertNotIn('Authorization',kwargs['headers'])
        conn.close.assert_called_once()

    def test_reject_big_response(self):
        conn,reply=fake_connection(headers={'Content-Length':str(MAX_BYTES+1)})
        with patch('website_auditor.fetch._connection',return_value=conn): r=fetch('https://example.com/')
        self.assertIsNotNone(r.error); reply.read1.assert_not_called(); conn.close.assert_called_once()

    def test_redirect_hops_bounded(self):
        conns=[fake_connection(302,headers={'Location':'/again'})[0] for _ in range(4)]
        with patch('website_auditor.fetch._connection',side_effect=conns) as dial:
            r=fetch('https://example.com/')
        self.assertEqual(dial.call_count,4); self.assertIn('Redirect limit',r.error)

    def test_redirect_to_nonpublic_stops(self):
        conn,_=fake_connection(302,headers={'Location':'http://127.0.0.1/'})
        with patch('website_auditor.fetch._connection',return_value=conn) as dial:
            r=fetch('https://example.com/')
        self.assertEqual(dial.call_count,1); self.assertIsNotNone(r.error)

    def test_oversize_chunked_response_bounded(self):
        conn,reply=fake_connection(chunks=([b'x'*65536]*32+[b'x']))
        with patch('website_auditor.fetch._connection',return_value=conn): r=fetch('https://example.com/')
        self.assertIn('limit',r.error); self.assertEqual(len(r.body),0)

    def test_unexpected_compression(self):
        conn,reply=fake_connection(headers={'Content-Encoding':'gzip'})
        with patch('website_auditor.fetch._connection',return_value=conn): r=fetch('https://example.com/')
        self.assertIn('compressed',r.error); reply.read1.assert_not_called()
