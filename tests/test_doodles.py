import math
import unittest

from studio import doodles

SVG = ('<svg viewBox="0 0 100 80"><g stroke="#FFFFFF" stroke-width="2" fill="none" transform="translate(10 0) scale(2)">'
       '<path d="M0 0h10v10M5 5l3 4"/><g data-move="shake"><circle cx="20" cy="20" r="5" stroke="#27D3F5"/></g>'
       '<path stroke-dasharray="4 2" d="M0 30h20"/></g><metadata>ignored</metadata></svg>')


class DoodleTests(unittest.TestCase):
    def test_reads_lines_places_and_colours(self):
        width, height, strokes = doodles.read(SVG)
        self.assertEqual((width, height, len(strokes)), (100, 80, 4))
        self.assertEqual(strokes[0].points[-1], (30, 20))
        self.assertAlmostEqual(strokes[0].length, 40)
        self.assertEqual((strokes[2].colour, strokes[2].move, strokes[2].width), ("#27D3F5", "shake", 4))
        self.assertAlmostEqual(strokes[2].length, 2 * math.pi * 10, delta=0.3)

    def test_a_half_drawn_line_is_half_as_long(self):
        stroke = doodles.read(SVG)[2][0]
        line = doodles.visible(stroke, 0.5)[0]
        self.assertAlmostEqual(sum(math.dist(a, b) for a, b in zip(line, line[1:])), 20)

    def test_every_frame_is_covered_once_and_all_lines_finish(self):
        for seconds in (1, 4, 11):
            frames = seconds * 30
            stops = [b for _, b in doodles.times(doodles.read(SVG)[2], seconds)]
            self.assertLess(max(stops), seconds)
            rows = doodles.animate(SVG, [1080, 1920], [90, 430, 900, 800], frames, 30, 0.06, "in")
            spans = sorted({tuple(r.split(",")[1:3]) for r in rows.splitlines() if r.startswith("Dialogue")})
            self.assertTrue(all(a[1] == b[0] for a, b in zip(spans, spans[1:])))

    def test_dots_without_length_can_be_animated(self):
        dots = '<svg viewBox="0 0 100 80"><path stroke-width="6" d="M10 10L10 10"/><path stroke-width="6" d="M40 40"/><path d="M5 5L60 60"/></svg>'
        rows = doodles.animate(dots, [1080, 1920], [90, 430, 900, 800], 60, 30, 0.06, "in")
        self.assertEqual(rows.splitlines()[-1].count("m "), 2 + 3)

    def test_unknown_things_are_refused(self):
        with self.assertRaises(doodles.DoodleError):
            doodles.read('<svg viewBox="0 0 9 9"><path d="M0 0C1 1 2 2 3 3"/></svg>')
        with self.assertRaises(doodles.DoodleError):
            doodles.read('<svg viewBox="0 0 9 9"><path data-move="fly" d="M0 0h3"/></svg>')


if __name__ == "__main__":
    unittest.main()
