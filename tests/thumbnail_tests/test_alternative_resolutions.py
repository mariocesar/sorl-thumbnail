import os
import unittest
from unittest import mock

from sorl.thumbnail import get_thumbnail
from sorl.thumbnail.base import ThumbnailBackend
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


class AlternativeResolutionCropTest(unittest.TestCase):
    def test_pixel_crop_is_scaled_for_alternative_resolution(self):
        settings.THUMBNAIL_ALTERNATIVE_RESOLUTIONS = [2]
        self.addCleanup(
            setattr, settings, "THUMBNAIL_ALTERNATIVE_RESOLUTIONS", []
        )
        engine = mock.Mock()
        engine.get_image_ratio.return_value = 2.0
        engine.create.return_value = object()
        engine.get_image_size.return_value = (200, 100)

        with (
            mock.patch("sorl.thumbnail.base.default") as default,
            mock.patch("sorl.thumbnail.base.ImageFile"),
        ):
            default.engine = engine
            ThumbnailBackend()._create_alternative_resolutions(
                object(),
                "100x50",
                {"crop": "10px 20px", "format": "JPEG", "quality": 80},
                "thumb.jpg",
            )

        geometry, options = engine.create.call_args.args[1:]
        self.assertEqual(geometry, (200, 100))
        self.assertEqual(options["crop"], "20px 40px")
