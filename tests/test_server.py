import sys,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from local_server import make_server

class ServerTest(unittest.TestCase):
    def test_only_local_host_and_public_output_files_are_served(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'Sportovni-prehled.html').write_text('test dashboard');(root/'assets/photos').mkdir(parents=True)
            (root/'assets/photos/example.jpg').write_bytes(b'test-only');(root/'private').mkdir();(root/'private/data.json').write_text('{}')
            server=make_server(root);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                self.assertEqual(server.server_address[0],'127.0.0.1')
                url=f'http://127.0.0.1:{server.server_port}'
                with urllib.request.urlopen(url+'/') as response:self.assertEqual(response.read(),b'test dashboard')
                with urllib.request.urlopen(url+'/assets/photos/example.jpg') as response:self.assertEqual(response.read(),b'test-only')
                for path in ['/private/data.json','/assets/%2e%2e/private/data.json','/assets/']:
                    with self.assertRaises(urllib.error.HTTPError) as raised:urllib.request.urlopen(url+path)
                    self.assertIn(raised.exception.code,(403,404));raised.exception.close()
                request=urllib.request.Request(url+'/',headers={'Host':'untrusted.invalid'})
                with self.assertRaises(urllib.error.HTTPError) as raised:urllib.request.urlopen(request)
                self.assertEqual(raised.exception.code,403);raised.exception.close()
            finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
