"""Startup fingerprints detect changed/new/deleted source without exposing settings."""
from pathlib import Path
import tempfile
import unittest
from pptflow.runtime_identity import RuntimeIdentity


class RuntimeIdentityTests(unittest.TestCase):
    def test_source_drift_and_no_credential_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory)
            (app/'src').mkdir(); (app/'config').mkdir()
            source = app/'src/example.py'; source.write_text('version = 1')
            (app/'config/provider.local.json').write_text('{"apiKey":"never-expose"}')
            identity = RuntimeIdentity(app/'project', 8080, app)
            report = identity.report(app/'project')
            self.assertEqual(report['changedSinceStart'], [])
            self.assertEqual(report['sourceFiles'], 1)
            self.assertNotIn('never-expose', str(report))
            source.write_text('version = 2')
            self.assertEqual(identity.report(app/'project')['changedSinceStart'], ['src/example.py'])
            source.unlink(); (app/'src/new.py').write_text('new = True')
            self.assertEqual(identity.report(app/'project')['changedSinceStart'], ['src/example.py','src/new.py'])
