"""Build-time release history must not leak drafts or accept untranslated versions/UI names."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / 'website/plugins/changelog-pages.cjs'


@unittest.skipUnless(PLUGIN.exists() and shutil.which('node'), 'requires the website checkout and Node')
class ChangelogPages(unittest.TestCase):
    def node(self, expression, success=True):
        code = 'const c=require(' + json.dumps(str(PLUGIN)) + ');' + expression
        result = subprocess.run(['node', '-e', code], capture_output=True, text=True, encoding='utf8')
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout

    def test_only_published_sections_from_060(self):
        text = '# Changelog\n\n## [Unreleased]\nSECRET\n\n## [0.6.0] - 2026-12-03\nPublished\n\n## [0.5.0]\nOlder'
        output = self.node('console.log(c.releaseBody(' + json.dumps(text) + '))')
        self.assertIn('Published', output)
        self.assertNotIn('SECRET', output)
        self.assertNotIn('Older', output)

    def test_release_image_address_becomes_the_page_file(self):
        url = 'https://raw.githubusercontent.com/openfashion-labs/ac9_cloth_sim/v0.8.0/docs/en/img/a.png'
        self.assertEqual(self.node('console.log(c.localImages(' + json.dumps(f'![x]({url})') + '))').strip(), '![x](img/a.png)')

    def test_manual_address_becomes_the_page_file(self):
        site = 'https://openfashion-labs.github.io/ac9_cloth_sim/'
        text = f'[a]({site}features/run/#draft) [b]({site}troubleshooting/) [c]({site}) [d]({site}ja/about/)'
        self.assertEqual(self.node('console.log(c.localImages(' + json.dumps(text) + '))').strip(),
                         f'[a](features/run.md#draft) [b](troubleshooting.md) [c]({site}) [d]({site}ja/about/)')

    def test_mismatched_or_duplicate_versions_fail(self):
        self.node("c.checkVersions('## [0.6.0]', '## 0.7.0')", False)
        self.node("c.checkVersions('## [0.6.0]\\n## [0.6.0]', '## 0.6.0\\n## 0.6.0')", False)

    def test_same_order_required(self):
        self.node("c.checkVersions('## [0.7.0]\\n## [0.6.0]', '## 0.6.0\\n## 0.7.0')", False)

    def test_real_ui_name_and_sample_numbers(self):
        self.node("c.checkTerms('「セットアップ」「自己接触」「完了: 27 秒、47 フレーム」', '| Setup | セットアップ |\\n| Done | 完了: {0} 秒、{1} フレーム |')")
        self.node("c.checkTerms('「準備」', '| Setup | セットアップ |')", False)
        # only the newest version's section is checked: an older one keeps the names of its day
        self.node("if (c.newestSection('# x\\n\\n## 0.7.0 — d\\n\\n「新」\\n\\n## 0.6.0 — d\\n\\n「旧」\\n') !== '## 0.7.0 — d\\n\\n「新」\\n\\n') process.exit(1)")

    def test_candidate_versions_and_names(self):
        self.node('c.generateChangelogPages(' + json.dumps(str(ROOT)) + ')')

    def test_sidebar_order_survives_copying_an_older_changelog_position(self):
        inputs = ['index', 'install', 'installation', 'about', 'changelog']
        output = self.node(
            'const items = ' + json.dumps(inputs) + '.map(id => ({type: "doc", id}));'
            'console.log(JSON.stringify(c.placeChangelogInSidebar(items).map(item => item.id)));'
        )
        self.assertEqual(json.loads(output), ['index', 'changelog', 'install', 'installation', 'about'])

    def test_sidebar_build_fails_if_installation_entry_is_missing(self):
        self.node(
            'c.placeChangelogInSidebar([{type: "doc", id: "index"}, {type: "doc", id: "changelog"}])',
            False,
        )

    def test_pending_approval_rejects_named_unreleased_english(self):
        self.node("c.checkApproval('## [0.6.0] - Unreleased\\nSECRET', c.EMPTY_JA, false)", False)
        self.assertEqual(self.node("console.log(c.releaseBody('## [0.6.0] - Unreleased\\nSECRET'))").strip(), '')

    def test_pending_approval_rejects_unversioned_japanese(self):
        self.node("c.checkApproval('', c.EMPTY_JA + '\\n## 未公開\\nSECRET', false)", False)
        self.node("c.checkApproval('', c.EMPTY_JA, false)")

    def test_pending_approval_rejects_unreleased_repository_text(self):
        self.node("c.checkApproval('## [Unreleased]\\nSECRET\\n## [0.5.0]\\nOlder', c.EMPTY_JA, false)", False)


if __name__ == '__main__':
    unittest.main()
