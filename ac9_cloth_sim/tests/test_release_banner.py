"""The bar at the top of the site about the newest release is made from the changelogs, not written by hand."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / 'website/plugins/release-banner.cjs'


@unittest.skipUnless(PLUGIN.exists() and shutil.which('node'), 'requires the website checkout and Node')
class ReleaseBanner(unittest.TestCase):
    def node(self, expression, success=True):
        code = 'const c=require(' + json.dumps(str(PLUGIN)) + ');' + expression
        result = subprocess.run(['node', '-e', code], capture_output=True, text=True, encoding='utf8')
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout

    def test_newest_heading_in_both_styles(self):
        out = self.node("console.log(JSON.stringify([c.newestRelease('# x\\n\\n## 0.8.0 — 2026-12-30\\n\\n## 0.7.0 — 2026-12-16\\n'),"
                        "c.newestRelease('# x\\n\\n## [0.8.0] - 2026-12-30\\n\\n## [0.7.0] - 2026-12-16\\n')]))")
        self.assertEqual(json.loads(out), [{'version': '0.8.0', 'date': '2026-12-30'}] * 2)

    def test_unreleased_or_undated_is_not_a_release(self):
        self.node("c.newestRelease('## [Unreleased]\\n\\n## 未公開\\n')", False)
        out = self.node("console.log(JSON.stringify(c.newestRelease('## [Unreleased]\\n\\n## [0.7.0] - 2026-12-16\\n')))")
        self.assertEqual(json.loads(out)['version'], '0.7.0')

    def test_real_changelogs_give_one_versioned_id_and_two_links(self):
        out = json.loads(self.node('console.log(JSON.stringify(c.releaseBanner(' + json.dumps(str(ROOT)) + ', "/ac9_cloth_sim/")))'))
        self.assertEqual(out['id'], 'release-' + out['version'])
        self.assertIn('href="/ac9_cloth_sim/ja/changelog"', out['ja'])
        self.assertIn('href="/ac9_cloth_sim/changelog"', out['en'])
        self.assertIn(out['date'], out['ja'])
        self.assertIn(out['date'], out['en'])


if __name__ == '__main__':
    unittest.main()
