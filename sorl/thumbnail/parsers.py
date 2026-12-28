import re

from sorl.thumbnail.helpers import ThumbnailError, toint

bgpos_pat = re.compile(r'^(?P<value>\d+)(?P<unit>%|px)$')
geometry_pat = re.compile(r'^(?P<x>\d+)?(?:x(?P<y>\d+))?$')
color_pat = re.compile(r'^#?(?P<hex>[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$')


class ThumbnailParseError(ThumbnailError):
    pass


def parse_geometry(geometry, ratio=None):
    """
    Parses a geometry string syntax and returns a (width, height) tuple
    """
    m = geometry_pat.match(geometry)

    def syntax_error():
        return ThumbnailParseError('Geometry does not have the correct '
                                   'syntax: %s' % geometry)

    if not m:
        raise syntax_error()
    x = m.group('x')
    y = m.group('y')
    if x is None and y is None:
        raise syntax_error()
    if x is not None:
        x = int(x)
    if y is not None:
        y = int(y)
    if x == 0 or y == 0:
        raise ThumbnailParseError(
            'Geometry dimensions must be positive: %s' % geometry
        )
        # calculate x or y proportionally if not set but we need the image ratio
    # for this
    if ratio is not None:
        ratio = float(ratio)
        if x is None:
            x = toint(y * ratio)
        elif y is None:
            y = toint(x / ratio)
    return x, y


def parse_crop(crop, xy_image, xy_window):
    """
    Returns x, y offsets for cropping. The window area should fit inside
    image but it works out anyway
    """

    x_alias_percent = {
        'left': '0%',
        'center': '50%',
        'right': '100%',
    }
    y_alias_percent = {
        'top': '0%',
        'center': '50%',
        'bottom': '100%',
    }
    xy_crop = crop.split(' ')

    if len(xy_crop) == 1:
        if crop in x_alias_percent:
            x_crop = x_alias_percent[crop]
            y_crop = '50%'
        elif crop in y_alias_percent:
            y_crop = y_alias_percent[crop]
            x_crop = '50%'
        else:
            x_crop, y_crop = crop, crop
    elif len(xy_crop) == 2:
        x_crop, y_crop = xy_crop
        x_crop = x_alias_percent.get(x_crop, x_crop)
        y_crop = y_alias_percent.get(y_crop, y_crop)
    else:
        raise ThumbnailParseError('Unrecognized crop option: %s' % crop)

    def get_offset(crop, epsilon):
        m = bgpos_pat.match(crop)
        if not m:
            raise ThumbnailParseError('Unrecognized crop option: %s' % crop)
        value = int(m.group('value'))  # we only take ints in the regexp
        unit = m.group('unit')
        if unit == '%':
            value = epsilon * value / 100.0

        # return ∈ [0, epsilon]
        return int(max(0, min(value, epsilon)))

    offset_x = get_offset(x_crop, xy_image[0] - xy_window[0])
    offset_y = get_offset(y_crop, xy_image[1] - xy_window[1])
    return offset_x, offset_y


def parse_cropbox(cropbox):
    """
    Returns x, y, x2, y2 tuple for cropping.
    """
    if isinstance(cropbox, str):
        parts = cropbox.split(',')
    else:
        try:
            parts = list(cropbox)
        except TypeError:
            raise ThumbnailParseError(
                'cropbox must be "x,y,x2,y2", not %r' % (cropbox,)
            )

    coords = []
    for part in parts:
        # bool is an int subclass, and a float coordinate only makes sense
        # when it is a whole number of pixels
        if isinstance(part, bool) or (isinstance(part, float) and not part.is_integer()):
            raise ThumbnailParseError(
                'cropbox coordinates must be integers, not %r' % (cropbox,)
            )
        try:
            coords.append(int(part.strip()) if isinstance(part, str) else int(part))
        except (TypeError, ValueError):
            raise ThumbnailParseError(
                'cropbox coordinates must be integers, not %r' % (cropbox,)
            )

    if len(coords) != 4:
        raise ThumbnailParseError(
            'cropbox must have four coordinates "x,y,x2,y2", not %r' % (cropbox,)
        )

    x, y, x2, y2 = coords
    if x2 <= x or y2 <= y:
        raise ThumbnailParseError(
            'cropbox must not be empty or inverted, not %r' % (cropbox,)
        )
    return x, y, x2, y2


def parse_color(color):
    """
    Parses a #rgb or #rrggbb color and returns a (red, green, blue) tuple
    """
    m = color_pat.match(color)

    if not m:
        raise ThumbnailParseError(
            f'padding_color must be a hex color like #fff or #ffffff, not {color!r}'
        )

    digits = m.group('hex')

    if len(digits) == 3:
        digits = ''.join(digit * 2 for digit in digits)

    return tuple(bytes.fromhex(digits))
