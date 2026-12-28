# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure layout tests; dimensions include the dark band."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.seam_labels import boxes, overlaps


class TestSeamLabels(unittest.TestCase):
    def check(self, labels, obstacles=()):
        result = boxes(labels, (1000, 700), obstacles)
        self.assertEqual(len(result), len(labels))
        for i, (a, b, c, d) in enumerate(result):
            self.assertTrue(0 <= a < c <= 1000 and 0 <= b < d <= 700)
            self.assertEqual((c - a, d - b), labels[i][2:])
            self.assertFalse(any(overlaps(result[i], q) for q in result[:i] + list(obstacles)))
        return result

    def test_still(self):
        self.assertEqual(self.check([(50, 50, 80, 20), (500, 20, 90, 20)]),
                         [(10, 52, 90, 72), (455, 22, 545, 42)])

    def test_close_pair(self):
        a, b, diff = self.check([(550, 340, 68, 20), (595, 340, 68, 20), (572, 310, 170, 20)])
        self.assertLess(a[2], 550)
        self.assertGreater(b[0], 595)
        self.assertEqual(diff, (487, 312, 657, 332))

    def test_reverse_order(self):
        a, b = self.check([(595, 340, 68, 20), (550, 340, 68, 20)])
        self.assertGreater(a[0], 595)
        self.assertLess(b[2], 550)

    def test_long_names_at_corner(self):
        self.check([(10, 698, 180, 20), (14, 698, 220, 20), (10, 693, 330, 20)])

    def test_on_top_of_name(self):
        self.check([(70, 200, 220, 25), (990, 2, 70, 25)], [(20, 170, 345, 230)])

    def test_empty(self):
        self.assertEqual(self.check([]), [])

    def test_dense_names_keep_every_box(self):
        labels = [(500+i%2*8, 350+i//2, 150+i, 20) for i in range(12)]
        placed = boxes(labels, (1000, 700), paired=False)
        self.assertEqual(len(placed), len(labels))
        for i, box in enumerate(placed):
            self.assertFalse(any(overlaps(box, q) for q in placed[:i]))
            self.assertEqual((box[2]-box[0], box[3]-box[1]), labels[i][2:])

    def test_name_with_start_line_stays_one_group(self):
        labels = [(500, 350, 180, 47), (505, 350, 90, 20)]
        placed = boxes(labels, (1000, 700), paired=False)
        self.assertFalse(overlaps(*placed))
        self.assertEqual(placed[0][3]-placed[0][1], 47)

    def test_dimension_avoids_earlier_name_and_dimensions(self):
        taken = [(450, 310, 650, 335), (450, 350, 650, 375)]
        placed = boxes([(550, 330, 120, 20)], (1000, 700), taken, paired=False)[0]
        self.assertFalse(any(overlaps(placed, q) for q in taken))


if __name__ == '__main__':
    unittest.main()
