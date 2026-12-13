package study.solvealoud.glasses

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Matrix
import android.graphics.Paint
import androidx.exifinterface.media.ExifInterface
import com.meta.wearable.dat.camera.types.PhotoData
import java.io.ByteArrayOutputStream

// Only newly drawn pixels are encoded. No input container, thumbnails or EXIF are copied.
internal fun makePreview(photo: PhotoData): Bitmap {
    val transform = Matrix()
    val input = when (photo) {
        is PhotoData.Bitmap -> photo.bitmap
        is PhotoData.HEIC -> {
            val buffer = photo.data.duplicate().apply { rewind() }
            require(buffer.remaining() in 1..MAX_BYTES)
            val raw = ByteArray(buffer.remaining()).also { buffer.get(it) }
            val info = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeByteArray(raw, 0, raw.size, info)
            val sample = sampleFor(info.outWidth, info.outHeight)
            val exif = raw.inputStream().use { ExifInterface(it) }
            if (exif.isFlipped) transform.postScale(-1f, 1f)
            transform.postRotate(exif.rotationDegrees.toFloat())
            val options = BitmapFactory.Options().apply { inSampleSize = sample }
            requireNotNull(BitmapFactory.decodeByteArray(raw, 0, raw.size, options))
        }
    }
    val source = if (input.config == Bitmap.Config.HARDWARE)
        requireNotNull(input.copy(Bitmap.Config.ARGB_8888, false)) else input
    val (w, h) = previewSize(source.width, source.height)
    val output = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
    val canvas = Canvas(output)
    canvas.drawColor(android.graphics.Color.WHITE)
    canvas.drawBitmap(source, null, android.graphics.Rect(0, 0, w, h), Paint(Paint.FILTER_BITMAP_FLAG))
    if (transform.isIdentity) return output
    return Bitmap.createBitmap(output, 0, 0, w, h, transform, true)
}

internal fun jpegBytes(bitmap: Bitmap): ByteArray {
    val bytes = ByteArrayOutputStream().use {
        check(bitmap.compress(Bitmap.CompressFormat.JPEG, 94, it))
        it.toByteArray()
    }
    check(bytes.size in 4..MAX_BYTES)
    return bytes
}
