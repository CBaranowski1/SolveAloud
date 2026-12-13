package study.solvealoud.glasses

internal const val MAX_BYTES = 25 * 1024 * 1024
private const val LONG_EDGE = 3200

internal fun sampleFor(width: Int, height: Int): Int {
    require(width in 1..16384 && height in 1..16384 && width.toLong() * height <= 64000000)
    var sample = 1
    while (maxOf(width, height) / (2 * sample) >= LONG_EDGE ||
        (width.toLong() * height) / (sample * sample) > 16000000) sample *= 2
    return sample
}

internal fun previewSize(width: Int, height: Int): Pair<Int, Int> {
    sampleFor(width, height)
    val edge = maxOf(width, height)
    if (edge <= LONG_EDGE) return width to height
    return maxOf(1, width * LONG_EDGE / edge) to maxOf(1, height * LONG_EDGE / edge)
}
