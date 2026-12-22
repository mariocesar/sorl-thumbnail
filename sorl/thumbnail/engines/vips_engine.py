from io import BytesIO

import pyvips

from sorl.thumbnail.base import EXTENSIONS
from sorl.thumbnail.conf import settings
from sorl.thumbnail.engines.base import EngineBase
from sorl.thumbnail.helpers import EngineError
from sorl.thumbnail.parsers import parse_color

# Pillow raises DecompressionBombError above this
MAX_PIXELS = 2 * 89478485

# This module is imported with the first thumbnail, both apply to the whole process
pyvips.cache_set_max(settings.THUMBNAIL_VIPS_CACHE_MAX)
# Refuse the loaders libvips doesn't fuzz, such as PDF, SVG and ImageMagick
pyvips.block_untrusted_set(True)


def background(color, image):
    """Band values of a padding_color for the image, without alpha"""
    rgb = list(parse_color(color))
    bands = image.bands - 1 if image.hasalpha() else image.bands
    return rgb if bands >= 3 else [sum(rgb) / 3]


def each_frame(image, operation):
    """Run the operation on every frame of an animation, libvips stacks them top to bottom"""
    height = image.get_page_height()
    if height == image.height:
        return operation(image)
    frames = [operation(image.crop(0, top, image.width, height))
              for top in range(0, image.height, height)]
    joined = pyvips.Image.arrayjoin(frames, across=1).copy()
    joined.set_type(pyvips.GValue.gint_type, 'page-height', frames[0].height)
    return joined


class Engine(EngineBase):
    def create(self, image, geometry, options):
        """
        An animated source written as GIF keeps every frame,
        other formats take the first frame
        """
        height = image.get_page_height()
        if options['format'] != 'GIF' or height == image.height:
            image = image.crop(0, 0, image.width, height).copy()
            # Without it a still resized to twice the height is not read as two frames
            image.remove('page-height')
        return super().create(image, geometry, options)

    def get_image(self, source):
        data = source.read()
        # Raise on a truncated source like PIL instead of filling it with grey
        image = pyvips.Image.new_from_buffer(data, '', fail_on='truncated')
        # Only the header is read so far, check the size before decoding, per frame like Pillow
        pixels = image.width * image.height
        if pixels > MAX_PIXELS:
            raise EngineError(f'The image has {pixels} pixels, more than the limit of {MAX_PIXELS}')
        animated = image.get('vips-loader') == 'gifload_buffer'
        # Only the first frame when all of them add up to more than the limit
        if animated and pixels * image.get_n_pages() <= MAX_PIXELS:
            # Every frame stacked top to bottom, see each_frame()
            image = pyvips.Image.new_from_buffer(data, '', fail_on='truncated', n=-1)
        return image

    def get_image_size(self, image):
        return image.width, image.get_page_height()

    def is_valid_image(self, raw_data):
        try:
            # Decode every pixel, a truncated file only fails there
            self.get_image(BytesIO(raw_data)).avg()
        except (pyvips.Error, EngineError):
            return False
        return True

    def _orientation(self, image):
        return image.autorot()

    def _flip_dimensions(self, image):
        return image.get_typeof('orientation') and image.get('orientation') in (5, 6, 7, 8)

    def colorspace(self, image, geometry, options):
        if options['format'] == 'JPEG' and image.hasalpha():
            if settings.THUMBNAIL_FLATTEN and options.get('flatten') not in ('off', False):
                # Composite onto a background before JPEG drops the alpha channel, like PIL
                color = options['padding_color'] if options.get('padding') else '#ffffff'
                image = image.flatten(background=background(color, image))
            else:
                # Show the color stored under transparent pixels, like PIL
                image = image.extract_band(0, n=image.bands - 1)
        return super().colorspace(image, geometry, options)

    def _colorspace(self, image, colorspace):
        if colorspace == 'RGB':
            return image.colourspace('srgb')
        if colorspace == 'GRAY':
            return image.colourspace('b-w')
        return image

    def _remove_border(self, image, image_width, image_height):
        # One box for the whole animation, a box per frame makes the picture jump
        layers = [image.crop(0, offset, image_width, image_height)
                  for offset in range(0, image.height, image_height)]
        if image.hasalpha():
            # A border is plain on black and on white, whatever color is under transparent pixels
            layers = [layer.flatten(background=color) for layer in layers for color in (0, 255)]
        left, top, right, bottom = image_width, image_height, 0, 0
        for layer in layers:
            # The top left pixel is the border color
            x, y, width, height = layer.find_trim(background=layer.getpoint(0, 0))
            if width and height:  # else the layer is plain
                left, top = min(left, x), min(top, y)
                right, bottom = max(right, x + width), max(bottom, y + height)
        if left >= right or top >= bottom:  # the image is plain
            return image
        # Don't remove too much, like PIL
        max_x, max_y = int(image_width / 3.5), int(image_height / 3.5)
        left, top = min(left, max_x), min(top, max_y)
        right, bottom = max(right, image_width - max_x), max(bottom, image_height - max_y)
        return self._crop(image, right - left, bottom - top, left, top)

    def _entropy_crop(self, image, geometry_width, geometry_height, image_width, image_height):
        width = min(geometry_width, image_width)
        height = min(geometry_height, image_height)
        # The first frame picks the window for all of them, one per frame makes the picture jump
        window = image.crop(0, 0, image_width, image_height).smartcrop(
            width, height, interesting='entropy')
        return self._crop(image, width, height, -window.xoffset, -window.yoffset)

    def _scale(self, image, width, height):
        return each_frame(image, lambda frame: frame.thumbnail_image(
            width, height=height, size='force', no_rotate=True))

    def _crop(self, image, width, height, x_offset, y_offset):
        return each_frame(image, lambda frame: frame.crop(x_offset, y_offset, width, height))

    def _cropbox(self, image, x, y, x2, y2):
        return self._crop(image, x2 - x, y2 - y, x, y)

    def _rounded(self, image, r):
        width, height = self.get_image_size(image)
        r = min(r, width // 2, height // 2)
        # A circle in each corner and a cross between them, without the blocked SVG loader
        mask = pyvips.Image.black(width, height)
        for x in (r, width - 1 - r):
            for y in (r, height - 1 - r):
                mask = mask.draw_circle(255, x, y, r, fill=True)
        mask = mask.draw_rect(255, 0, r, width, height - 2 * r, fill=True)
        mask = mask.draw_rect(255, r, 0, width - 2 * r, height, fill=True)
        if image.hasalpha():
            image = image.extract_band(0, n=image.bands - 1)
        return image.bandjoin(mask.replicate(1, image.height // height))

    def _blur(self, image, radius):
        if not image.hasalpha():
            return each_frame(image, lambda frame: frame.gaussblur(radius))
        # Weigh each pixel by its alpha, so the color under transparent pixels doesn't bleed in
        return each_frame(image, lambda frame: frame.premultiply().gaussblur(
            radius).unpremultiply().cast(image.format))

    def _padding(self, image, geometry, options):
        color = background(options['padding_color'], image)
        if image.hasalpha():
            color.append(255)
        return each_frame(image, lambda frame: frame.gravity(
            'centre', geometry[0], geometry[1], extend='background', background=color))

    def write(self, image, options, thumbnail):
        if options['format'] == 'JPEG' and image.hasalpha():
            # rounded adds alpha after colorspace, so composite it like flatten
            color = options['padding_color'] if options.get('padding') else '#ffffff'
            image = image.flatten(background=background(color, image))
        super().write(image, options, thumbnail)

    def _get_raw_data(self, image, format_, quality, image_info=None, progressive=False):
        options = {'keep': 'icc'}  # drop EXIF and XMP, keep the color profile
        if format_ in ('JPEG', 'WEBP', 'AVIF'):
            options['Q'] = quality
        if format_ == 'JPEG':
            options['interlace'] = progressive
        return image.write_to_buffer('.' + EXTENSIONS[format_], **options)
