import os
import unittest

from PIL import Image

from sorl.thumbnail import get_thumbnail
from sorl.thumbnail.conf import settings
from sorl.thumbnail.engines.pil_engine import Engine as PILEngine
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

        with open(path) as fp:
            engine = PILEngine()
            self.assertEqual(engine.get_image_size(engine.get_image(ImageFile(file_=fp))), (75, 75))

    @unittest.skipIf(
        'pil_engine' not in settings.THUMBNAIL_ENGINE
        and 'vips_engine' not in settings.THUMBNAIL_ENGINE,
        'the other engines change the source image while making the first thumbnail',
    )
    def test_pixel_crop(self):
        # only rows 100 to 200 are white, the part both sizes should show
        source = Image.new('L', (100, 400))
        source.paste(255, (0, 100, 100, 200))
        source.save(os.path.join(settings.MEDIA_ROOT, 'pixel_crop.png'))

        th = get_thumbnail('pixel_crop.png', '50x50', crop='0px 50px', format='PNG')

        path = os.path.join(settings.MEDIA_ROOT, th.name.replace('.png', '@2x.png'))
        with Image.open(path) as im:
            self.assertEqual(im.size, (100, 100))
            self.assertEqual(im.convert('L').getextrema(), (255, 255))
