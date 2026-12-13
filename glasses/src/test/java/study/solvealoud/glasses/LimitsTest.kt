package study.solvealoud.glasses

import org.junit.Assert.*
import org.junit.Test

class LimitsTest {
    @Test fun smallerPagesAreNeverUpscaled() {
        assertEquals(800 to 1200, previewSize(800, 1200))
        assertEquals(3200 to 2400, previewSize(6400, 4800))
        assertEquals(2400 to 3200, previewSize(4800, 6400))
        assertEquals(3200 to 1, previewSize(16384, 1))
    }

    @Test fun unreasonableImagesFailBeforeDecoding() {
        for ((width, height) in listOf(-2 to 4, 0 to 0, 16385 to 2, 8192 to 8192, Int.MAX_VALUE to 2)) {
            assertTrue(runCatching { sampleFor(width, height) }.isFailure)
        }
    }

    @Test fun samplingUsesPowerOfTwoAndBoundsPixelCount() {
        for (w in 1..16384 step 71) {
            val h = minOf(16384, 64000000 / w)
            val s = sampleFor(w, h)
            assertTrue(s > 0 && (s and (s - 1)) == 0)
            assertTrue(w.toLong() * h / (s * s) <= 16000000)
            val (width, height) = previewSize(w, h)
            assertTrue(width in 1..3200 && height in 1..3200)
        }
    }
}
