package com.umccare.feature.records

import android.graphics.Color
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import com.umccare.core.network.PatientDto
import com.umccare.feature.booking.formatDateVi
import com.umccare.feature.booking.formatInstantDateTime
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.OutputStream

internal data class RecordPdf(val filename: String, val title: String, val lines: List<String>)

private fun PatientDto.heading() = "$fullName   ·   Ngày sinh ${formatDateVi(birthDate)}"

internal fun prescriptionPdf(patient: PatientDto, record: EnrichedPrescription): RecordPdf {
    val rx = record.prescription
    return RecordPdf("don-thuoc-${rx.id.take(8)}.pdf", "Đơn thuốc điện tử", buildList {
        add(patient.heading())
        add("Mã đơn ${rx.id}   ·   Phiên bản ${rx.revision}")
        add("Ngày ký ${formatInstantDateTime(rx.finalizedAt ?: record.visit.signedAt)}")
        record.departmentName?.let { add("Khoa $it") }
        add("Chẩn đoán: ${record.note.diagnosis.ifBlank { "Chưa ghi nhận" }}")
        rx.lines.forEachIndexed { index, line ->
            add("${index + 1}. ${line.nameSnapshot.orEmpty()} (${line.medicineCode})   ·   Số lượng ${line.quantity}")
            add("Liều dùng: ${line.doseText}")
            line.instruction?.takeIf { it.isNotBlank() }?.let { add("Hướng dẫn: $it") }
        }
        record.note.assessment.ifBlank { record.note.findings }.takeIf { it.isNotBlank() }?.let { add("Ghi chú: $it") }
    })
}

internal fun labPdf(patient: PatientDto, record: EnrichedLabResult): RecordPdf {
    val result = record.result
    return RecordPdf("xet-nghiem-${result.id.take(8)}.pdf", "Kết quả xét nghiệm", buildList {
        add(patient.heading())
        add("Mã chỉ định ${result.orderId}   ·   Phiên bản ${result.revision}")
        add("Công bố ${formatInstantDateTime(result.publishedAt)}")
        record.departmentName?.let { add("Khoa $it") }
        result.items.forEachIndexed { index, item ->
            add("${index + 1}. ${item.testName.orEmpty()} (${item.testCode})   ·   ${item.valueText} ${item.unit.orEmpty()}")
            add("Tham chiếu: ${item.referenceRange ?: "—"}   ·   Cờ kết quả: ${item.flag ?: "—"}")
        }
        record.diagnosis?.let { add("Chẩn đoán: $it") }
        record.assessment?.let { add("Nhận xét: $it") }
    })
}

@Composable
internal fun rememberPdfExport(document: RecordPdf): (() -> Unit)? {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var pending by remember { mutableStateOf<RecordPdf?>(null) }
    fun notifyUser(message: String) = Toast.makeText(context, message, Toast.LENGTH_LONG).show()
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/pdf")) { uri ->
        val snapshot = pending
        if (uri == null || snapshot == null || snapshot != document) {
            pending = null
            if (uri != null) notifyUser("Hồ sơ đã thay đổi. Vui lòng xuất lại PDF.")
            return@rememberLauncherForActivityResult
        }
        scope.launch {
            try {
                withContext(Dispatchers.IO) {
                    checkNotNull(context.contentResolver.openOutputStream(uri, "wt")).use { snapshot.writeTo(it) }
                }
                notifyUser("Đã lưu tệp PDF.")
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                notifyUser("Không lưu được PDF. Hãy thử chọn thư mục khác.")
            } finally {
                pending = null
            }
        }
    }
    if (pending != null) return null
    return {
        pending = document
        try {
            launcher.launch(document.filename)
        } catch (_: android.content.ActivityNotFoundException) {
            pending = null
            notifyUser("Không tìm thấy ứng dụng chọn nơi lưu tệp.")
        }
    }
}

internal fun RecordPdf.writeTo(output: OutputStream) {
    val pdf = PdfDocument()
    try {
        renderPages(pdf)
        pdf.writeTo(output)
    } finally {
        pdf.close()
    }
}

private fun RecordPdf.renderPages(pdf: PdfDocument) {
    val body = TextPaint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
        textSize = 12f
        color = Color.rgb(24, 45, 71)
    }
    val heading = TextPaint(body).apply {
        textSize = 18f
        typeface = Typeface.DEFAULT_BOLD
        color = Color.rgb(25, 93, 183)
    }
    fun page(number: Int) = pdf.startPage(PdfDocument.PageInfo.Builder(595, 842, number).create()).apply {
        canvas.drawText("HQH Care   ·   $title", 40f, 49f, heading)
        canvas.drawText("Bản sao từ ứng dụng   ·   Trang $number", 40f, 813f, body)
    }
    var number = 1
    var current = page(number)
    var y = 75
    try {
        for (text in lines) {
            val layout = StaticLayout.Builder.obtain(text, 0, text.length, body, 515)
                .setAlignment(Layout.Alignment.ALIGN_NORMAL).setLineSpacing(3f, 1f).build()
            var first = 0
            while (first < layout.lineCount) {
                val top = layout.getLineTop(first)
                if (y + layout.getLineBottom(first) - top > 780) {
                    pdf.finishPage(current)
                    current = page(++number)
                    y = 75
                }
                var end = first + 1
                while (end < layout.lineCount && y + layout.getLineBottom(end) - top <= 780) end++
                val height = layout.getLineBottom(end - 1) - top
                current.canvas.apply {
                    save()
                    clipRect(40, y, 555, y + height)
                    translate(40f, (y - top).toFloat())
                    layout.draw(this)
                    restore()
                }
                y += height
                first = end
            }
            y += 8
        }
    } finally {
        pdf.finishPage(current)
    }
}
