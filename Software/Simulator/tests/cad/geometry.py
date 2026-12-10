"""Small 3D vector and rotation helpers for the parametric CAD recipes."""
import math

X_AXIS = (1.0, 0.0, 0.0)
Y_AXIS = (0.0, 1.0, 0.0)
Z_AXIS = (0.0, 0.0, 1.0)


def add(a, b):
    return tuple(p + q for p, q in zip(a, b))


def scale(a, factor):
    return tuple(p * factor for p in a)


def dot(a, b):
    return sum(p * q for p, q in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def rotation(axis, degrees):
    """Right-handed rotation matrix about a world axis, as CadQuery's rotate."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    x, y, z = axis
    return ((c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s),
            (y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s),
            (z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)))


def multiply(first, second):
    """Matrix product first x second (second is applied first)."""
    columns = list(zip(*second))
    return tuple(tuple(dot(row, column) for column in columns) for row in first)


def apply(matrix, vector):
    return tuple(dot(row, vector) for row in matrix)


def identity():
    return rotation(Z_AXIS, 0)


def tidy(value, digits=6):
    """Round away float noise such as 7.799999999999997, and -0.0."""
    return round(value, digits) + 0.0


def tidy_vector(vector):
    return tuple(tidy(v) for v in vector)
