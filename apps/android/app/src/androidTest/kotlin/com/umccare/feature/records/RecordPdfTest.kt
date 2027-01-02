package com.umccare.feature.records

import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class RecordPdfTest {
    @Test fun longVietnameseResultCanBeReopenedAndRenderedAcrossPages() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val file = File.createTempFile("sample", ".pdf", context.cacheDir)
        try {
            val sample = RecordPdf("sample.pdf", "Kết quả xét nghiệm", listOf(
                "Người khám thử nghiệm", "Chỉ số thử nghiệm, kết quả và khoảng tham chiếu. ".repeat(400)
            ))
            file.outputStream().use { sample.writeTo(it) }
            val descriptor = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY)
            PdfRenderer(descriptor).use { reader ->
                assertTrue(reader.pageCount > 1)
                for (index in 0 until reader.pageCount) {
                    reader.openPage(index).use { page ->
                        val bitmap = Bitmap.createBitmap(page.width, page.height, Bitmap.Config.ARGB_8888)
                        bitmap.eraseColor(Color.WHITE)
                        page.render(bitmap, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                        // Inspect the body separately from the repeated header and footer.
                        assertTrue((75..125).any { y -> (40..550).any { x ->
                            Color.red(bitmap.getPixel(x, y)) < 180
                        } })
                        bitmap.recycle()
                    }
                }
            }
        } finally {
            file.delete()
        }
    }
}
