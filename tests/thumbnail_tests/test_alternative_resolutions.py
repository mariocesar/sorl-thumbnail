import os
from subprocess import Popen
from unittest import mock

from PIL import Image

from sorl.thumbnail import default, get_thumbnail
from sorl.thumbnail.conf import settings
from sorl.thumbnail.images import ImageFile

from .utils import BaseStorageTestCase


class AlternativeResolutionsTest(BaseStorageTestCase):
    name = 'retina.jpg'

    def setUp(self):
        settings.THUMBNAIL_ALTERNATIVE_RESOLUTIONS = [1.5, 2]
        super().setUp()
        self.maxDiff = None

    def tearDown(self):
        super().tearDown()
        settings.THUMBNAIL_ALTERNATIVE_RESOLUTIONS = []

    def test_retina(self):
        get_thumbnail(self.image, '50x50')

        cache_path = "test/cache/91/bb/91bb06cf9169e4c52132bb113f2d4c0d"
        actions = [
            f"exists: {cache_path}.jpg",

            # save regular resolution, same as in StorageTestCase
            "open: retina.jpg",
            f"save: {cache_path}.jpg",
            f"get_available_name: {cache_path}.jpg",
            f"exists: {cache_path}.jpg",

            # save the 1.5x resolution version
            f"save: {cache_path}@1.5x.jpg",
            f"get_available_name: {cache_path}@1.5x.jpg",
            f"exists: {cache_path}@1.5x.jpg",

            # save the 2x resolution version
            f"save: {cache_path}@2x.jpg",
            f"get_available_name: {cache_path}@2x.jpg",
            f"exists: {cache_path}@2x.jpg"
        ]
        self.assertEqual(self.log, actions)

        path = os.path.join(settings.MEDIA_ROOT, f"{cache_path}@1.5x.jpg")

        with Image.open(path) as image:
            self.assertEqual(image.size, (75, 75))

    def read_png(self, thumbnail, suffix=''):
        name = thumbnail.name.replace('.png', f'{suffix}.png')
        with Image.open(thumbnail.storage.path(name)) as image:
            return image.convert('L')

    def test_center_crop(self):
        source = Image.new('L', (100, 400))
        source.paste(255, (0, 150, 100, 250))
        source.save(os.path.join(settings.MEDIA_ROOT, 'tall.png'))

        th = get_thumbnail('tall.png', '50x50', crop='center', format='PNG')
        regular = self.read_png(th)
        self.assertEqual(regular.size, (50, 50))
        if 'convert_engine' in settings.THUMBNAIL_ENGINE or 'pgmagick' in settings.THUMBNAIL_ENGINE:
            self.assertEqual(regular.getextrema(), (255, 255))
        else:
            # Lanczos blends a few rows at the black/white boundary.
            self.assertGreaterEqual(regular.getextrema()[0], 230)
            self.assertEqual(regular.crop((0, 4, 50, 46)).getextrema(), (255, 255))

        # At 1.5x the band starts on a half pixel. Compare with a standalone 75px crop.
        with mock.patch.object(settings, 'THUMBNAIL_ALTERNATIVE_RESOLUTIONS', []):
            direct = get_thumbnail('tall.png', '75x75', crop='center', format='PNG')
        middle = self.read_png(th, '@1.5x')
        self.assertEqual(middle.size, (75, 75))
        self.assertEqual(middle.tobytes(), self.read_png(direct).tobytes())
        retina = self.read_png(th, '@2x')
        self.assertEqual(retina.size, (100, 100))
        self.assertEqual(retina.getextrema(), (255, 255))

    def test_stripes(self):
        settings.THUMBNAIL_ALTERNATIVE_RESOLUTIONS = [2]
        source = Image.frombytes('L', (200, 200), bytes([0, 255]) * 20000)
        source.save(os.path.join(settings.MEDIA_ROOT, 'stripes.png'))

        th = get_thumbnail('stripes.png', '100x100', format='PNG')
        self.assertEqual(self.read_png(th).size, (100, 100))
        retina = self.read_png(th, '@2x')
        self.assertEqual(retina.size, source.size)
        self.assertEqual(retina.tobytes(), source.tobytes())

    def test_options_are_local_to_each_output(self):
        write = default.engine.write
        crops = []

        def write_and_modify(image, options, thumbnail):
            crops.append(options['crop'])
            self.assertNotIn('written', options['image_info'])
            write(image, options, thumbnail)
            options['crop'] = 'center'
            options['image_info']['written'] = True

        with mock.patch.object(default.engine, 'write', write_and_modify):
            get_thumbnail(self.image, '40x20', crop='0px 10px', format='PNG')
        self.assertEqual(crops, ['0px 10px', '0px 15px', '0px 20px'])

    def test_wand_closes_source_and_clones(self):
        if 'wand_engine' not in settings.THUMBNAIL_ENGINE:
            self.skipTest('only Wand uses native MagickWand handles')
        from wand.image import Image as WandImage
        from wand.resource import DestroyedResourceError

        # Keep the objects alive to check explicit cleanup independently of __del__.
        clone = WandImage.clone
        clones = []

        def track(source):
            result = clone(source)
            clones.append((source, result))
            return result

        with mock.patch.object(WandImage, 'clone', track):
            get_thumbnail(self.image, '40x40')
            self.assertEqual(len(clones), 3)
            with self.assertRaises(NotImplementedError):
                get_thumbnail(self.image, '30x30', crop='smart')
            with mock.patch.object(ImageFile, 'write', side_effect=OSError):
                with self.assertRaises(OSError):
                    get_thumbnail(self.image, '20x20')
        self.assertEqual(len(clones), 5)
        for source, thumbnail in clones:
            for image in (source, thumbnail):
                with self.assertRaises(DestroyedResourceError):
                    _ = image.resource

    def test_one_dimension_scales_the_rounded_geometry(self):
        # 50 / 1.5 rounds to 33. The 2x crop must be 66 pixels, not 67.
        for geometry, size, expected in [
            ('50', (150, 100), [(50, 33), (75, 49), (100, 66)]),
            ('x50', (100, 150), [(33, 50), (49, 75), (66, 100)]),
        ]:
            with self.subTest(geometry=geometry):
                name = f'{geometry}.png'
                Image.new('L', size).save(os.path.join(settings.MEDIA_ROOT, name))
                th = get_thumbnail(name, geometry, crop='center', format='PNG', upscale=False)
                sizes = [self.read_png(th, suffix).size for suffix in ('', '@1.5x', '@2x')]
                self.assertEqual(sizes, expected)

    def test_pixel_crop(self):
        # only rows 100 to 200 are white, the part both sizes should show
        source = Image.new('L', (100, 400))
        source.paste(255, (0, 100, 100, 200))
        source.save(os.path.join(settings.MEDIA_ROOT, 'pixel_crop.png'))

        th = get_thumbnail('pixel_crop.png', '50x50', crop='0px 50px', format='PNG')

        im = self.read_png(th, '@2x')
        self.assertEqual(im.size, (100, 100))
        self.assertEqual(im.getextrema(), (255, 255))

    def test_convert_commands_without_upscale(self):
        if 'convert_engine' not in settings.THUMBNAIL_ENGINE:
            self.skipTest('only the convert engine shells out')
        Image.new('L', (100, 400)).save(os.path.join(settings.MEDIA_ROOT, 'commands.png'))
        with mock.patch('subprocess.Popen', wraps=Popen) as popen:
            get_thumbnail('commands.png', '50x50', crop='center', upscale=False, format='PNG')

        convert = settings.THUMBNAIL_CONVERT.split()
        commands = [call.args[0] for call in popen.call_args_list
                    if call.args[0][:len(convert)] == convert]
        self.assertEqual(len(commands), 3)
        first, middle, last = commands
        self.assertEqual(first[first.index('-scale') + 1], '50x200!')
        self.assertEqual(middle[middle.index('-scale') + 1], '75x300!')
        self.assertNotIn('-scale', last)
        self.assertEqual(last[last.index('-crop') + 1], '100x100+0+150')
        sources = [next(arg for arg in cmd if arg.endswith('[0]')) for cmd in commands]
        self.assertEqual(len(set(sources)), 1)
        self.assertFalse(os.path.exists(sources[0][:-3]))
