"""Static contract for main-only publication candidates; not branch-policy proof."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]/'.github'/'workflows'


class PublicationGuards(unittest.TestCase):
    def assert_guard(self,name,job):
        text=(ROOT/name).read_text(encoding='utf-8')
        guard=text.split('  '+job+':\n',1)[1].splitlines()[0]
        self.assertIn("github.repository == 'bionic0x/meteoportinatx'",guard)
        self.assertIn("github.ref == 'refs/heads/main'",guard)
        self.assertIn("github.event_name == 'workflow_dispatch'",guard)
        self.assertIn("github.event_name == 'schedule'",guard)
        self.assertNotIn("pull_request",guard)
        self.assertIn('ref: ${{ github.sha }}',text)
        self.assertIn('persist-credentials: false',text)
        return guard

    def test_pages(self):
        self.assertIn("github.event_name == 'push'",self.assert_guard('deploy.yml','export-and-deploy'))

    def test_radar(self):
        self.assertIn("vars.PARES_RADAR_ACTIVO == 'true'",self.assert_guard('pares-radar-pluviometro.yml','pares'))


if __name__=='__main__':unittest.main()
