from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase

from sorl.thumbnail.admin.current import AdminImageWidget

from .models import Item
from .utils import BaseTestCase


class AdminImageWidgetTests(SimpleTestCase):
    def test_render_renderer_argument(self):
        w = AdminImageWidget()
        self.assertHTMLEqual(
            w.render('name', 'value', renderer=None),
            '<input type="file" name="name">'
        )


class AdminImageWidgetThumbnailTests(BaseTestCase):
    def test_saved_image(self):
        item, _ = self.create_image('widget.jpg', (200, 100))
        self.assertIn('<img', AdminImageWidget().render('image', item.image))

    def test_unsaved_upload(self):
        # The form comes back with the upload in it when validation fails. The
        # upload isn't in the storage, but another image has the same name there.
        self.create_image('widget.jpg', (200, 100))
        item = Item(image=SimpleUploadedFile('widget.jpg', b'not saved'))
        self.assertNotIn('<img', AdminImageWidget().render('image', item.image))
