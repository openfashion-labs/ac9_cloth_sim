# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent raw-literal counterexamples at the report boundary."""
import importlib.util
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from product_reports import check_sources,untyped_product_reports


class ProductReports(unittest.TestCase):
    def test_source_product_literals_are_explicit(self):
        root=Path(__file__).resolve().parents[1]
        spec=importlib.util.spec_from_file_location('product_report_ja',root/'i18n_ja.py')
        ja=importlib.util.module_from_spec(spec);spec.loader.exec_module(ja)
        self.assertEqual(check_sources(root,set(ja.JA)|set(ja.JA_CTX)),[])

    def test_bare_conditional_and_composed_mutations_fail(self):
        for expression in ('"Known"','"Known" if ok else name','MSG.message("Known") if ok else "Known"',
                           '"prefix " + "Known"','"Known" or name'):
            self.assertTrue(untyped_product_reports('op.report({"WARNING"},'+expression+')',{'Known'}),expression)

    def test_user_data_and_explicit_factories_remain_distinct(self):
        for expression in ('name','MSG.raw("Known")','MSG.message("Known")','MSG.message("{0}",name)',
                           'consume("Known")'):
            self.assertEqual(untyped_product_reports('op.report({"WARNING"},'+expression+')',{'Known'}),[],expression)

    def test_report_callbacks_and_ordinary_namesakes_are_distinct(self):
        for expression in ('"Known"','"Known" if ok else name','"Known" or name','"prefix " + "Known"'):
            for source in ('report({"WARNING"},'+expression+')',
                           'def show_placed(report):\n report(level,'+expression+')'):
                self.assertTrue(untyped_product_reports(source,{'Known'}),source)
        for source in ('SP.report(start_plan,"Known")','report(count,"Known",left)',
                       'def report(n,num,left):\n return "Known"'):
            self.assertEqual(untyped_product_reports(source,{'Known'}),[],source)


if __name__=='__main__':unittest.main()
