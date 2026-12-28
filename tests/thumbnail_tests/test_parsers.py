import unittest

from sorl.thumbnail.helpers import ThumbnailError
from sorl.thumbnail.parsers import parse_color, parse_crop, parse_cropbox, parse_geometry


class CropParserTestCase(unittest.TestCase):
    def test_alias_crop(self):
        crop = parse_crop('center', (500, 500), (400, 400))
        self.assertEqual(crop, (50, 50))
        crop = parse_crop('right', (500, 500), (400, 400))
        self.assertEqual(crop, (100, 50))

    def test_percent_crop(self):
        crop = parse_crop('50% 0%', (500, 500), (400, 400))
        self.assertEqual(crop, (50, 0))
        crop = parse_crop('10% 80%', (500, 500), (400, 400))
        self.assertEqual(crop, (10, 80))

    def test_px_crop(self):
        crop = parse_crop('200px 33px', (500, 500), (400, 400))
        self.assertEqual(crop, (100, 33))

    def test_bad_crop(self):
        self.assertRaises(ThumbnailError, parse_crop, '-200px', (500, 500), (400, 400))


class GeometryParserTestCase(unittest.TestCase):
    def test_geometry(self):
        g = parse_geometry('222x30')
        self.assertEqual(g, (222, 30))
        g = parse_geometry('222')
        self.assertEqual(g, (222, None))
        g = parse_geometry('x999')
        self.assertEqual(g, (None, 999))

    def test_zero_geometry(self):
        for geometry in ('0', '0x100', '100x0', 'x0'):
            with self.subTest(geometry=geometry):
                self.assertRaises(ThumbnailError, parse_geometry, geometry, 1.5)


class CropboxParserTestCase(unittest.TestCase):
    def test_cropbox(self):
        self.assertEqual(parse_cropbox('10,10,200,200'), (10, 10, 200, 200))
        self.assertEqual(parse_cropbox(' 10, 10, 200, 200 '), (10, 10, 200, 200))
        self.assertEqual(parse_cropbox((10, 10, 200, 200)), (10, 10, 200, 200))
        self.assertEqual(parse_cropbox([-10, -10, 200, 200]), (-10, -10, 200, 200))

    def test_bad_cropbox(self):
        for cropbox in (
            '10,10,10,200',  # empty width
            '10,10,200,10',  # empty height, used to divide by zero for the ratio
            '200,10,10,200',  # inverted
            '10,200,200,10',
            '1,2,3',
            '1,2,3,4,5',
            'a,b,c,d',
            '',
            (10, 10, 5, 200),
            (1.5, 0, 10, 10),
            None,
        ):
            with self.subTest(cropbox=cropbox):
                self.assertRaises(ThumbnailError, parse_cropbox, cropbox)


class ColorParserTestCase(unittest.TestCase):
    def test_color(self):
        self.assertEqual(parse_color('#ff0000'), (255, 0, 0))
        self.assertEqual(parse_color('#F00'), (255, 0, 0))
        self.assertEqual(parse_color('0080ff'), (0, 128, 255))
        for color in ('red', '#ff00', '#ff00000', ''):
            self.assertRaises(ThumbnailError, parse_color, color)
