package com.umccare.feature.booking

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.umccare.feature.account.AuthBrandBlue
import com.umccare.feature.chat.AssistantAlertDialog
import java.time.LocalDate
import java.time.YearMonth
import java.time.temporal.ChronoUnit

internal fun bookingMonthStart(year: Int, month: Int, today: LocalDate): LocalDate =
    maxOf(YearMonth.of(year, month).atDay(1), today)

internal fun bookingWeekOffset(today: LocalDate, date: LocalDate): Int =
    (ChronoUnit.DAYS.between(today, date).coerceAtLeast(0) / 7).toInt()

@Composable
internal fun BookingMonthPicker(
    initialDate: LocalDate,
    today: LocalDate,
    onDismiss: () -> Unit,
    onSelect: (LocalDate) -> Unit
) {
    var yearText by remember { mutableStateOf(initialDate.year.toString()) }
    val year = yearText.toIntOrNull()?.takeIf { it in today.year..9999 }
    val keyboard = LocalSoftwareKeyboardController.current
    AssistantAlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Chọn tháng & năm", fontWeight = FontWeight.Bold, fontSize = 17.sp) },
        text = {
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(enabled = year != null && year > today.year, onClick = { yearText = (year!! - 1).toString() }) {
                        Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, "Năm trước")
                    }
                    OutlinedTextField(
                        value = yearText,
                        onValueChange = { if (it.length <= 4 && it.all(Char::isDigit)) yearText = it },
                        modifier = Modifier.weight(1f).semantics { contentDescription = "Năm khám" },
                        label = { Text("Năm") }, singleLine = true,
                        isError = year == null,
                        textStyle = MaterialTheme.typography.titleMedium.copy(textAlign = TextAlign.Center),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number, imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { keyboard?.hide() })
                    )
                    IconButton(enabled = year == null || year < 9999, onClick = { yearText = ((year ?: today.year) + 1).toString() }) {
                        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, "Năm sau")
                    }
                }
                if (year == null) Text("Nhập năm từ ${today.year} đến 9999.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
                for (row in 0..3) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        for (column in 1..3) {
                            val month = row * 3 + column
                            val enabled = year != null && YearMonth.of(year, month) >= YearMonth.from(today)
                            val selected = year == initialDate.year && month == initialDate.monthValue
                            val colors = MaterialTheme.colorScheme
                            Surface(
                                selected = selected,
                                enabled = enabled,
                                modifier = Modifier.weight(1f).heightIn(min = 48.dp),
                                shape = MaterialTheme.shapes.medium,
                                color = if (selected) AuthBrandBlue else colors.surface,
                                border = if (selected) null else BorderStroke(1.dp, colors.outlineVariant),
                                contentColor = when {
                                    selected -> Color.White
                                    enabled -> colors.onSurface
                                    else -> colors.onSurface.copy(alpha = .38f)
                                },
                                onClick = { keyboard?.hide(); onSelect(bookingMonthStart(year!!, month, today)) }
                            ) {
                                Box(contentAlignment = Alignment.Center) {
                                    Text(
                                        month.toString().padStart(2, '0'),
                                        modifier = Modifier.clearAndSetSemantics { contentDescription = "Tháng $month" },
                                        fontSize = 16.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        softWrap = false
                                    )
                                }
                            }
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = { keyboard?.hide(); onSelect(today) }) { Text("Hôm nay", color = AuthBrandBlue) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Đóng") } }
    )
}
