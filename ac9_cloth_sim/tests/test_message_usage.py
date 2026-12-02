# SPDX-License-Identifier: GPL-3.0-or-later
"""Counterexamples are independent of the implementation's current call sites."""
from pathlib import Path
import unittest
from message_usage import analyze, scan


class MessageUsage(unittest.TestCase):
    def test_astra_counterexamples_are_rejected(self):
        cases = ('def run():\n m=MSG.message("x")\n return m*2',
                 'def consume(m):\n m.strip()\n return MSG.message("ok")\n'
                 'def run():\n return consume(MSG.message("x"))',
                 'def run():\n items=[MSG.message("x")]\n return [m.strip() for m in items]',
                 'def run():\n m=MSG.message("x")\n text=MSG.render(m)\n return 1 if text=="x" else 0')
        for source in cases:
            contracts={}
            for _ in range(5):
                found, errors=analyze(source,producers=contracts)
                contracts.update(found)
            self.assertTrue(errors,source)

    def test_product_consumers_respect_the_transport_contract(self):
        _producers, errors = scan(Path(__file__).resolve().parents[1])
        self.assertEqual(errors, [])

    def test_bad_string_and_data_uses_are_rejected(self):
        cases = ('m.strip()', 'm == "x"', 'f"{m}"', '"%s" % m', '"{}".format(m)',
                 '";".join([m])', 'len(m)', 'hash(m)', 'sorted([m,m])', 'm[0]',
                 'json.dumps({"reason":m})', 'consume(m)', '{m:1}', '{m}', 'MSG.raw(m)')
        for expression in cases:
            source = 'def run():\n m=MSG.message("Pair: {0}", "RawName")\n ' + expression
            self.assertTrue(analyze(source)[1], expression)

    def test_explicit_exits_and_composition_are_allowed(self):
        source = ('def run():\n m=MSG.message("Pair: {0}", "RawName")\n'
                  ' if m:\n  report({"INFO"}, MSG.message("result {0}", m))\n'
                  ' log(MSG.render(m))\n MSG.set_status(props,m)\n')
        self.assertEqual(analyze(source)[1], [])

    def test_display_text_is_not_used_as_operation_state(self):
        for condition in ('MSG.render(m) == "stopped"', 'text.startswith("stopped")'):
            source = ('def run():\n m=MSG.message("x")\n text=MSG.render(m)\n if '+condition+':\n  return 1')
            self.assertTrue(analyze(source)[1])

    def test_function_and_list_provenance_is_followed(self):
        source = ('def make():\n return MSG.message("Pair: {0}", "RawName")\n'
                  'def run():\n items=[]\n m=make()\n items.append(m)\n json.dumps(items)\n')
        producers, _ = analyze(source)
        self.assertIn('probe.make', producers)
        self.assertTrue(analyze(source, producers=producers)[1])

    def test_presence_and_heterogeneous_data_do_not_become_message_values(self):
        source = ('def make():\n return ("owner", MSG.message("Pair: {0}", "RawName"))\n'
                  'def run():\n data=make()\n log(data[0])\n report({"INFO"},data[1])\n')
        producers, _ = analyze(source)
        self.assertEqual(analyze(source,producers=producers)[1], [])
        source = ('def run():\n m=MSG.message("x")\n text=MSG.render(m) if m else ""\n log(text)')
        self.assertEqual(analyze(source)[1], [])


if __name__ == '__main__':
    unittest.main()
