# SPDX-License-Identifier: GPL-3.0-or-later
"""Detect the actual 0.5.0 user-entry omissions, not just HTTP success."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import check_installation_entry as entry


def page():
    return '<html><a href="'+entry.ENTRY+'">Install</a></html>'


def catalog(version='0.6.0'):
    index={'data':[]};links=[]
    for package,ver,tag in (('ac9_cloth_sim',version,'v'+version),('ac9_cloth_sim_runtime','1.0.0','runtime-1.0.0')):
        archive='https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/'+tag+'/'+package+'-'+ver+'.zip'
        index['data'].append({'id':package,'version':ver,'archive_url':archive})
        links.append('<a draggable="true" href="'+archive+'?'+urlencode({'repository':entry.INDEX,'platforms':'windows-x64'})+'">Drag</a>')
    links.append('<a href="https://github.com/openfashion-labs/ac9_cloth_sim/releases/download/v'+version+'/ac9_cloth_sim-'+version+'-full.zip">ZIP</a>')
    return '<h1>AC9 Cloth Sim '+version+'</h1>'+''.join(links),index


class Entry(unittest.TestCase):
    def sources(self,root):
        for name in entry.SOURCES:
            path=root/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text('[Install]('+entry.ENTRY+')\n',encoding='utf-8')

    def test_all_six_source_entries_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.sources(root)
            self.assertEqual(entry.check_sources(root)['source_pages'],6)
            for name in entry.SOURCES:
                self.sources(root);(root/name).write_text('No entry',encoding='utf-8')
                with self.subTest(name=name),self.assertRaises(ValueError):entry.check_sources(root)

    def test_preparation_text_rejected_in_each_language(self):
        for stale in ('公開準備中','正式公開前','まだ利用できません','まだ配布していません',
                      'not available yet','not published yet','in preparation',
                      'candidate is not published','The public release remains 0.4.0'):
            with self.subTest(stale=stale),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);self.sources(root)
                with (root/'docs/en/index.md').open('a',encoding='utf-8') as stream:stream.write(stale)
                with self.assertRaises(ValueError):entry.check_sources(root)
                with self.assertRaises(ValueError):entry.check_page(page()+stale,'public page')

    def test_hidden_markdown_link_cannot_substitute_for_entry(self):
        link='[Install]('+entry.ENTRY+')'
        for hidden in ('<!--'+link+'-->','```text\n'+link+'\n```','<details>'+link+'</details>'):
            with self.subTest(hidden=hidden),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);self.sources(root);(root/'README.md').write_text(hidden,encoding='utf-8')
                with self.assertRaises(ValueError):entry.check_sources(root)

    def test_script_link_is_not_a_rendered_entry(self):
        with self.assertRaises(ValueError):entry.check_page('<script>'+page()+'</script>','page')
        entry.check_page(page()+'<script>not published yet</script>','page')

    def test_real_drag_links_and_full_alternative(self):
        html,index=catalog()
        self.assertEqual(entry.check_drag_page(html,index),{'drag_links':2,'version':'0.6.0'})

    def test_visible_heading_cannot_remain_at_previous_version(self):
        html,index=catalog()
        with self.assertRaisesRegex(ValueError,'displayed version'):
            entry.check_drag_page(html.replace('<h1>AC9 Cloth Sim 0.6.0</h1>','<h1>AC9 Cloth Sim 0.5.0</h1>'),index)

    def test_wrong_repository_platform_duplicate_and_missing_full_fail(self):
        html,index=catalog()
        for broken in (html.replace('repository=','wrong='),html.replace('windows-x64','linux-x64'),
                       html+html,html[:html.rfind('<a href=')],html.replace('draggable="true"','')):
            with self.subTest(broken=broken),self.assertRaises(ValueError):entry.check_drag_page(broken,index)

    def test_built_site_requires_every_user_route(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for route in entry.ROUTES:
                path=root/route/'index.html';path.parent.mkdir(parents=True,exist_ok=True);path.write_text(page(),encoding='utf-8')
            folder=root/'extensions/preview';folder.mkdir(parents=True)
            html,index=catalog();(folder/'index.html').write_text(html,encoding='utf-8');(folder/'index.json').write_text(json.dumps(index),encoding='utf-8')
            self.assertEqual(entry.check_build(root)['rendered_pages'],4)
            with self.assertRaisesRegex(ValueError,'manifest'):entry.check_build(root,expected_version='0.7.0')
            (root/'ja/install/index.html').write_text(page()+'公開準備中',encoding='utf-8')
            with self.assertRaises(ValueError):entry.check_build(root)

    def test_http_200_does_not_mask_stale_page_or_previous_catalog_version(self):
        class Response:
            status=200
            def __init__(self,text):self.text=text
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self):return self.text.encode('utf-8')
        html,index=catalog()
        def get(request,**kwargs):
            url=request.full_url
            return Response(json.dumps(index) if url==entry.INDEX else html if url==entry.ENTRY else page())
        with patch.object(entry.urllib.request,'urlopen',side_effect=get):
            self.assertEqual(entry.check_public('0.6.0')['version'],'0.6.0')
            with self.assertRaisesRegex(ValueError,'different application version'):entry.check_public('0.7.0')
        with patch.object(entry.urllib.request,'urlopen',return_value=Response(page()+'公開準備中')):
            with self.assertRaises(ValueError):entry.check_public('0.6.0')


if __name__=='__main__':unittest.main()
