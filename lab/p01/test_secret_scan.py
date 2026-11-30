"""TP-T09-04 positive control: planted synthetic secrets are found; clean files are not flagged;
matched text never appears in the report."""
import json
import os
import tempfile
import unittest

from secret_scan import CANARY, scan


class SecretScanTests(unittest.TestCase):
    def test_planted_values_detected_and_not_echoed(self):
        fake_jwt = 'eyJ' + 'a' * 20 + '.eyJ' + 'b' * 20 + '.' + 'c' * 20
        fake_key = 'sk-' + 'Z' * 30
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, 'log.txt'), 'w') as f:
                f.write('x %s y\n%s\n{"refresh_token": "%s"}\n' % (CANARY, fake_jwt, 'r' * 12))
            with open(os.path.join(d, 'blob.bin'), 'wb') as f:
                f.write(b'\x00\x01' + fake_key.encode() + b'\xff')
            with open(os.path.join(d, 'clean.txt'), 'w') as f:
                f.write('nothing here; sk- short; eyJ short\n')
            r = scan([d])
        found = {(os.path.basename(h['file']), h['pattern']) for h in r['unexpected_hits']}
        self.assertEqual(found, {('log.txt', 'canary_value'), ('log.txt', 'jwt'), ('log.txt', 'token_field'),
                                 ('blob.bin', 'openai_key')})
        report = json.dumps(r)
        for secret in (CANARY, fake_jwt, fake_key, 'r' * 12):
            self.assertNotIn(secret, report)
        self.assertEqual(r['files_scanned'], 3)


if __name__ == '__main__':
    unittest.main()
