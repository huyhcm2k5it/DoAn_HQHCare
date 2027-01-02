package com.umccare.feature.chat

import com.umccare.core.network.AvailableSlotDto
import java.time.Instant

fun validateSuggestedSlot(card: ChatCard, slot: AvailableSlotDto?, price: Long?, now: Instant = Instant.now()): String? = when {
    slot == null || slot.remainingCapacity <= 0 -> "Giờ đã chọn không còn chỗ. Hãy chọn lại lịch."
    slot.slotId != card.slotId || slot.doctorId != card.doctorId || slot.serviceId != card.serviceId -> "Lịch không khớp gợi ý. Hãy tra lại lịch."
    runCatching { Instant.parse(slot.startAt) != Instant.parse(card.startAt) || !Instant.parse(slot.startAt).isAfter(now) }.getOrDefault(true) -> "Giờ khám đã thay đổi hoặc đã qua. Hãy tra lại lịch."
    price != card.price -> "Giá đã thay đổi. Hãy kiểm tra giá hiện tại và chọn lại lịch để xác nhận."
    else -> null
}
