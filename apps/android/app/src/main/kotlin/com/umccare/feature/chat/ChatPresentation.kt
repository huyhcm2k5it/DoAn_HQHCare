package com.umccare.feature.chat

import java.text.Normalizer
import java.util.Locale

/** A request-specific waiting label. The API returns a complete reply, without progress events. */
fun chatWaitingLabel(turn: ChatTurn?, lastAction: String?): String {
    if (turn?.suggestionId != null) return "Đang kiểm tra lại lịch khám"
    val words = Normalizer.normalize(turn?.text.orEmpty().lowercase(Locale.ROOT), Normalizer.Form.NFD)
        .replace(Regex("\\p{M}+"), "").replace('đ', 'd')
    return when {
        Regex("\\b(gia|phi|re nhat|re hon|bao nhieu tien|chi phi)\\b").containsMatchIn(words) -> "Đang tra cứu chi phí"
        Regex("\\b(o dau|dia chi|vi tri|quay|tang may)\\b").containsMatchIn(words) -> "Đang tra cứu địa điểm"
        Regex("\\b(giay to|thu tuc|mang gi|chuan bi|bao hiem|bhyt)\\b").containsMatchIn(words) -> "Đang tra cứu hướng dẫn"
        Regex("\\b(lich|dat kham|gio kham|ngay mai|ngay kia|hom nay|tuan sau)\\b").containsMatchIn(words) -> "Đang tìm lịch khám"
        Regex("\\b(dich vu|khoa nao|nhung khoa|kham gi)\\b").containsMatchIn(words) -> "Đang tra cứu dịch vụ"
        lastAction in setOf("ASK_MISSING_SLOT", "PRESENT_OPTIONS", "ASK_CONFIRMATION", "NO_MATCH") -> "Đang tìm lịch phù hợp"
        else -> "Đang xử lý yêu cầu"
    }
}
