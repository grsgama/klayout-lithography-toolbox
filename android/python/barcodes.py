"""Bar codes as rows of 0 and 1 (1: dark), for tools.py. QR and Data Matrix come from the
packages segno and ppf.datamatrix."""

# Of Code 128: widths of bar, space, bar, space, bar, space, for each value
CODE128 = """212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 122132 122231 113222
123122 123221 223211 221132 221231 213212 223112 312131 311222 321122 321221 312212 322112 322211 212123 212321 232121
111323 131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 113123 113321 133121 313121 211331
231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 314111 221411 431111 111224 111422 121124 121421
141122 141221 112214 112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 111242 121142 121241 114212
124112 124211 411212 421112 421211 212141 214121 412121 111143 111341 131141 114113 114311 411113 411311 113141 114131
311141 411131""".split()
START_B, START_C, STOP = "211214", "211232", "2331112"


def datamatrix(text):
    from ppf.datamatrix import DataMatrix
    if not text.isascii():
        raise ValueError("Data Matrix: only letters without accents, digits and signs")
    return DataMatrix(text).matrix


def qr(text):
    import segno
    return [list(row) for row in segno.make_qr(text, error="m").matrix]


def code128(text):
    if not all(" " <= c <= "~" for c in text):
        raise ValueError("Code 128: only letters without accents, digits and signs")
    if text.isdigit() and len(text) % 2 == 0:  # two digits in each symbol
        start, pattern, values = 105, START_C, [int(text[i:i + 2]) for i in range(0, len(text), 2)]
    else:
        start, pattern, values = 104, START_B, [ord(c) - 32 for c in text]
    check = (start + sum(i * v for i, v in enumerate(values, 1))) % 103
    widths = pattern + "".join(CODE128[v] for v in [*values, check]) + STOP
    return [[bit for i, width in enumerate(widths) for bit in [1 - i % 2] * int(width)]]


# Name: (function, clear modules that readers need around the code)
KINDS = {"datamatrix": (datamatrix, 1), "qr": (qr, 4), "code128": (code128, 10)}
