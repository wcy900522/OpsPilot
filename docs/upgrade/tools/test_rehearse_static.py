import tempfile
import unittest
from pathlib import Path

from rehearse_static import digest, rehearse, stage, switch


class StaticRehearsalTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name) / 'dist'
        self.sandbox = Path(tmp.name) / 'sandbox'
        for root in (self.store, self.sandbox):
            (root / 'assets').mkdir(parents=True)
        self.old, self.a = self.fixture('before')
        self.new, self.b = self.fixture('after')
        self.new.update(previous_release_id='before', before_index_sha256=self.old['released_index_sha256'])
        switch(self.sandbox, stage(self.old, self.a, self.store, self.sandbox), self.old)

    def fixture(self, version):
        name = f'assets/{version}.js'
        data = version.encode()
        (self.store / name).write_bytes(data)
        entry = self.store / (version + '.html')
        html = f'<script src="/{name}"></script>'.encode()
        entry.write_bytes(html)
        return {'release_id': version, 'released_index_sha256': digest(html),
                'candidate_manifest': {'index.html': digest(html), name: digest(data)}}, entry

    def assert_not_switched(self, pattern):
        with self.assertRaisesRegex(ValueError, pattern):
            stage(self.new, self.b, self.store, self.sandbox)
        self.assertEqual((self.sandbox / 'index.html').read_bytes(), self.a.read_bytes())

    def test_corrupt(self):
        (self.store / 'assets/after.js').write_bytes(b'corrupt')
        self.assert_not_switched('asset digest mismatch')

    def test_missing(self):
        (self.store / 'assets/after.js').unlink()
        self.assert_not_switched('missing or linked')

    def test_undeclared(self):
        del self.new['candidate_manifest']['assets/after.js']
        self.assert_not_switched('not in manifest')

    def test_immutable_url(self):
        self.new['candidate_manifest']['assets/before.js'] = digest(b'changed')
        self.assert_not_switched('asset digest mismatch')

    def test_wrong_history(self):
        self.new['previous_release_id'] = 'unrelated'
        with self.assertRaisesRegex(ValueError, 'ancestry'):
            rehearse(self.old, self.new, self.a, self.b, self.store)


if __name__ == '__main__':
    unittest.main()
