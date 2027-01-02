package com.umccare.feature.booking

import org.junit.Assert.*
import org.junit.Test
import java.time.LocalDate

class BookingMonthPickerTest {
    @Test fun startsAtFirstDayOfChosenFutureMonth() {
        assertEquals(LocalDate.of(2028, 2, 1), bookingMonthStart(2028, 2, LocalDate.of(2027, 12, 31)))
    }
    @Test fun currentOrPastMonthCannotSelectBeforeToday() {
        val today = LocalDate.of(2027, 1, 3)
        assertEquals(today, bookingMonthStart(2027, 1, today))
        assertEquals(today, bookingMonthStart(2026, 12, today))
    }
    @Test fun weekRailContainsChosenDateAcrossMonthsAndYears() {
        val today = LocalDate.of(2027, 1, 3)
        for (target in listOf(LocalDate.of(2027, 2, 1), LocalDate.of(2028, 1, 1), LocalDate.of(2028, 2, 29))) {
            val weekStart = today.plusWeeks(bookingWeekOffset(today, target).toLong())
            assertTrue(target >= weekStart && target < weekStart.plusDays(7))
        }
        assertEquals(0, bookingWeekOffset(today, today.minusDays(1)))
    }
}
