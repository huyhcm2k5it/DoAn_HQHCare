package com.umccare.feature.chat

import com.google.gson.Gson
import com.umccare.core.network.AvailableSlotDto
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.*
import org.junit.Test
import retrofit2.Response
import java.io.IOException
import java.time.Instant

@OptIn(ExperimentalCoroutinesApi::class)
class ChatControllerTest {
    private val card = ChatCard("suggestion", "slot17", "dept", "doc", "svc", "Bác sĩ", "HQH", "2027-01-02T10:00:00Z", 280000, "")
    private class FakeApi : ChatApi {
        val requests = mutableListOf<ChatTurn>()
        var result: suspend (ChatTurn) -> Response<ChatReply> = { Response.success(ChatReply("s", it.version + 1, "RESPOND", "Trả lời", emptyList())) }
        override suspend fun create(request: ChatCreate) = Response.success(ChatSession("s", "2099-01-01T00:00:00Z", 0))
        override suspend fun send(id: String, request: ChatTurn): Response<ChatReply> { requests.add(request); return result(request) }
    }
    @Test fun retryPreservesEntireRequestAndAppendsOnce() = runTest {
        val api = FakeApi()
        val store = MemoryChatStore()
        val c = ChatController(api, store, this, { true })
        api.result = { throw IOException() }
        c.send("Tìm lịch khám mắt")
        advanceUntilIdle()
        val original = c.pending
        assertNotNull(original)
        // Recreate the controller like an activity/process restart.
        c.dispose()
        val restored = ChatController(api, store, this, { true })
        api.result = { Response.success(ChatReply("s", 1, "RESPOND", "Có lịch", emptyList())) }
        restored.retry()
        advanceUntilIdle()
        assertEquals(listOf(original, original), api.requests)
        assertEquals(2, restored.messages.size)
        assertNull(restored.pending)
    }
    @Test fun newConversationCancelsLateResponseAndErasesHistory() = runTest {
        val api = FakeApi()
        val delayed = CompletableDeferred<Response<ChatReply>>()
        api.result = { delayed.await() }
        val store = MemoryChatStore()
        val c = ChatController(api, store, this, { true })
        c.send("Xin chào")
        runCurrent()
        c.newConversation(clear = true)
        delayed.complete(Response.success(ChatReply("s", 1, "RESPOND", "Tin cũ", emptyList())))
        advanceUntilIdle()
        assertTrue(c.messages.isEmpty())
        assertTrue(store.load().messages.isEmpty())
        assertNull(store.load().session)
    }
    @Test fun changedAccountIgnoresLateReply() = runTest {
        val api = FakeApi()
        val delayed = CompletableDeferred<Response<ChatReply>>()
        api.result = { delayed.await() }
        var owner = true
        val c = ChatController(api, MemoryChatStore(), this, { owner })
        c.send("Câu hỏi riêng")
        runCurrent()
        owner = false
        delayed.complete(Response.success(ChatReply("s", 1, "RESPOND", "Tin của tài khoản cũ", emptyList())))
        advanceUntilIdle()
        assertEquals(1, c.messages.size)
    }
    @Test fun conflictsHaveDifferentRecovery() = runTest {
        for (code in listOf("STALE_CONTEXT", "STALE_SUGGESTION", "REQUEST_ID_CONFLICT")) {
            val api = FakeApi()
            val store = MemoryChatStore()
            api.result = { Response.error(409, "{\"error\":{\"code\":\"$code\"}}".toResponseBody("application/json".toMediaType())) }
            val c = ChatController(api, store, this, { true })
            c.send("Tìm lịch")
            advanceUntilIdle()
            assertNull(c.pending)
            assertNotNull(c.error)
            assertEquals(code == "STALE_SUGGESTION", store.load().session != null)
        }
    }
    @Test fun restoredCardsCannotBeUsedAndPositionPersists() = runTest {
        val api = FakeApi()
        val store = MemoryChatStore()
        store.save(ChatArchive(messages = listOf(ChatMessage("m", "Lịch", cards = listOf(card), validUntil = Long.MAX_VALUE)), x = .2f, y = .3f))
        val c = ChatController(api, store, this, { true })
        assertFalse(c.canUse(c.messages.single(), card))
        assertEquals(.2f, c.x)
        c.move(-2f, 3f); c.savePosition()
        assertEquals(0f, store.load().x)
        assertEquals(1f, store.load().y)
    }
    @Test fun rawJsonAndOmittedSuggestionMatchBackendContract() {
        val gson = Gson()
        val session = gson.fromJson("{\"session_id\":\"s\",\"expires_at\":\"2099-01-01T00:00:00Z\",\"context_version\":0}", ChatSession::class.java)
        assertEquals("s", session.id)
        val json = gson.toJson(ChatTurn("Câu hỏi", "request", 4))
        assertTrue(json.contains("\"context_version\":4"))
        assertFalse(json.contains("suggestion_id"))
    }
    @Test fun threeSeparateConversationsSurviveRestoreAndEvictOldest() = runTest {
        var counter = 0
        val sent = mutableListOf<Pair<String, ChatTurn>>()
        val api = object : ChatApi {
            override suspend fun create(request: ChatCreate) = Response.success(ChatSession("s${++counter}", "2099-01-01T00:00:00Z", 0))
            override suspend fun send(id: String, request: ChatTurn): Response<ChatReply> {
                sent += id to request
                return Response.success(ChatReply(id, request.version + 1, "RESPOND", "Trả lời ${request.text}", emptyList()))
            }
        }
        val store = MemoryChatStore()
        val c = ChatController(api, store, this, { true })
        c.send("Phiên 1"); advanceUntilIdle()
        val firstId = c.activeConversationId
        c.newConversation()
        assertTrue(c.messages.isEmpty())
        c.send("Phiên 2"); advanceUntilIdle()
        val secondId = c.activeConversationId
        c.newConversation()
        c.send("Phiên 3"); advanceUntilIdle()
        c.newConversation()
        c.send("Phiên 4"); advanceUntilIdle()
        assertEquals(3, c.conversations.size)
        assertFalse(c.conversations.any { it.id == firstId })
        c.switchConversation(secondId)
        assertEquals("Phiên 2", c.messages.first().text)
        c.send("Tiếp phiên 2"); advanceUntilIdle()
        assertEquals("s2", sent.last().first)
        assertEquals(1L, sent.last().second.version)
        assertEquals(2, c.conversations.first { it.title == "Phiên 4" }.messages.size)
        // Exercise the persisted JSON shape, including archive compatibility defaults.
        val gson = Gson()
        store.save(gson.fromJson(gson.toJson(store.load()), ChatArchive::class.java))
        val restored = ChatController(api, store, this, { true })
        assertEquals(secondId, restored.activeConversationId)
        assertEquals(4, restored.messages.size)
        assertEquals(3, restored.conversations.size)
        restored.newConversation(clear = true)
        assertEquals(1, restored.conversations.size)
        assertTrue(store.load().archivedThreads.isEmpty())
    }
    @Test fun expiredSessionCreatesSeparateConversation() = runTest {
        val store = MemoryChatStore()
        store.save(ChatArchive(messages = listOf(ChatMessage("old", "Lịch sử cũ", true)), session = ChatSession("expired", "2000-01-01T00:00:00Z", 4)))
        val c = ChatController(FakeApi(), store, this, { true })
        val oldId = c.activeConversationId
        c.send("Tìm lịch mới"); advanceUntilIdle()
        assertNotEquals(oldId, c.activeConversationId)
        assertEquals(2, c.conversations.size)
        assertEquals("Tìm lịch mới", c.messages.first().text)
        assertEquals(1, c.conversations.first { it.id == oldId }.messages.size)
    }
    @Test fun switchingWhileRequestPendingKeepsItsOwnRetry() = runTest {
        val api = FakeApi()
        val c = ChatController(api, MemoryChatStore(), this, { true })
        c.send("Phiên đầu"); advanceUntilIdle()
        val oldId = c.activeConversationId
        c.newConversation()
        val delayed = CompletableDeferred<Response<ChatReply>>()
        api.result = { delayed.await() }
        c.send("Tin đang chờ"); runCurrent()
        val waitingId = c.activeConversationId
        val request = c.pending
        c.switchConversation(oldId)
        delayed.complete(Response.success(ChatReply("s", 1, "RESPOND", "Phản hồi muộn", emptyList())))
        advanceUntilIdle()
        assertEquals(2, c.messages.size)
        c.switchConversation(waitingId)
        assertEquals(request, c.pending)
        assertEquals(1, c.messages.size)
    }
    @Test fun handoffKeepsExactSlotAndRejectsTimePriceAndCapacityChanges() {
        val now = Instant.parse("2027-01-01T00:00:00Z")
        val correct = AvailableSlotDto(card.slotId, doctorId = card.doctorId, serviceId = card.serviceId, startAt = card.startAt, endAt = "2027-01-02T10:30:00Z", remainingCapacity = 1)
        assertNull(validateSuggestedSlot(card, correct, card.price, now))
        assertNotNull(validateSuggestedSlot(card, correct.copy(slotId = "first09"), card.price, now))
        assertNotNull(validateSuggestedSlot(card, correct.copy(startAt = "2027-01-02T02:00:00Z"), card.price, now))
        assertNotNull(validateSuggestedSlot(card, correct.copy(remainingCapacity = 0), card.price, now))
        assertNotNull(validateSuggestedSlot(card, correct, 300000, now))
        assertNotNull(validateSuggestedSlot(card, correct, null, now))
        assertNotNull(validateSuggestedSlot(card, correct, card.price, Instant.parse("2027-01-03T00:00:00Z")))
    }
}
