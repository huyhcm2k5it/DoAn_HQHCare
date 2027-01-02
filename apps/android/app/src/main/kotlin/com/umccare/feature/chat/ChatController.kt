package com.umccare.feature.chat

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.google.gson.Gson
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import java.time.Instant
import java.util.UUID

class ChatController(
    private val api: ChatApi,
    private val store: ChatStore,
    private val scope: CoroutineScope,
    private val isOwner: () -> Boolean,
    val persistent: Boolean = true,
    private val clock: () -> Long = { Instant.now().epochSecond }
) {
    private var archive = store.load().let { old ->
        // Historical cards are display-only after a process/activity restart.
        old.copy(messages = old.messages.map { it.copy(validUntil = 0) })
    }
    var messages by mutableStateOf(archive.messages)
        private set
    var busy by mutableStateOf(false)
        private set
    var error by mutableStateOf<String?>(if (archive.pending != null) "Tin trước chưa nhận được phản hồi. Bạn có thể thử lại." else null)
        private set
    var pending by mutableStateOf(archive.pending)
        private set
    var open by mutableStateOf(false)
    var draft by mutableStateOf("")
    var x by mutableStateOf(archive.x)
        private set
    var y by mutableStateOf(archive.y)
        private set
    val modalHosts = mutableStateListOf<String>()
    val operations = mutableStateListOf<String>()
    var transfer by mutableStateOf<ChatCard?>(null)
    var conversations by mutableStateOf<List<ChatThread>>(emptyList())
        private set
    var activeConversationId by mutableStateOf(archive.threadId)
        private set
    private var job: Job? = null
    private var generation = 0

    init {
        if (pending?.suggestionId != null) {
            pending = null
            error = "Lựa chọn trước chưa xác nhận xong. Hãy tra lại lịch."
        }
        persist()
    }

    private fun currentThread() = ChatThread(
        archive.threadId, archive.createdAt,
        messages.firstOrNull { it.fromUser }?.text?.take(64) ?: "Cuộc trò chuyện mới",
        messages, archive.session, pending
    )
    private fun persist() {
        archive = archive.copy(messages = messages, pending = pending, x = x, y = y)
        store.save(archive)
        activeConversationId = archive.threadId
        conversations = (archive.archivedThreads + currentThread()).sortedByDescending { it.createdAt }
    }
    fun move(nx: Float, ny: Float) {
        x = nx.coerceIn(0f, 1f)
        y = ny.coerceIn(0f, 1f)
    }
    fun savePosition() = persist()
    fun snapToNearestCorner() {
        move(if (x < .5f) 0f else 1f, if (y < .5f) 0f else 1f)
        persist()
    }
    private fun invalidateCards() { messages = messages.map { it.copy(validUntil = 0) } }
    private fun stopWork() {
        generation++
        job?.cancel()
        busy = false
        transfer = null
        error = null
        draft = ""
    }
    fun newConversation(clear: Boolean = false) {
        stopWork()
        val history = if (clear) emptyList() else {
            val outgoing = currentThread().copy(messages = messages.map { it.copy(validUntil = 0) })
            (archive.archivedThreads + listOfNotNull(outgoing.takeIf { it.messages.isNotEmpty() }))
                .sortedBy { it.createdAt }.takeLast(2)
        }
        val created = maxOf(System.currentTimeMillis(), archive.createdAt + 1, (history.maxOfOrNull { it.createdAt } ?: 0) + 1)
        archive = ChatArchive(x = x, y = y, createdAt = created, archivedThreads = history)
        messages = emptyList()
        pending = null
        persist()
    }
    fun switchConversation(id: String) {
        if (id == archive.threadId || !isOwner()) return
        val incoming = archive.archivedThreads.firstOrNull { it.id == id } ?: return
        stopWork()
        val others = archive.archivedThreads.filter { it.id != id } + currentThread().copy(messages = messages.map { it.copy(validUntil = 0) })
        archive = archive.copy(threadId = incoming.id, createdAt = incoming.createdAt,
            session = incoming.session, archivedThreads = others)
        messages = incoming.messages.map { it.copy(validUntil = 0) }
        pending = incoming.pending?.takeIf { it.suggestionId == null }
        if (pending != null) error = "Tin trước chưa nhận được phản hồi. Bạn có thể thử lại."
        persist()
    }
    fun dispose() { generation++; job?.cancel() }

    fun canUse(message: ChatMessage, card: ChatCard): Boolean =
        !busy && pending == null && message.validUntil > clock() &&
            runCatching { Instant.parse(card.startAt).epochSecond > clock() }.getOrDefault(false)

    fun send(text: String = draft, card: ChatCard? = null) {
        if (busy || pending != null || text.isBlank() || text.length > 2000 || !isOwner()) return
        val session = archive.session
        if (session != null && !sessionAlive(session)) {
            if (card != null) {
                error = "Phiên đã hết hạn. Hãy tạo cuộc trò chuyện mới để tìm lại lịch."
                return
            }
            newConversation()
        }
        if (card != null && (archive.session == null || messages.none { m -> m.cards.any { it.suggestionId == card.suggestionId } && canUse(m, card) })) {
            error = "Lịch này đã hết hiệu lực. Bạn hãy tìm lại lịch."
            return
        }
        pending = ChatTurn(text.trim(), UUID.randomUUID().toString(), archive.session?.version ?: 0, suggestionId = card?.suggestionId)
        messages = messages + ChatMessage(pending!!.requestId, text.trim(), true)
        draft = ""
        persist()
        retry()
    }
    private fun sessionAlive(s: ChatSession) = runCatching { Instant.parse(s.expiresAt).epochSecond > clock() }.getOrDefault(false)

    fun retry() {
        if (busy || pending == null || !isOwner()) return
        val token = generation
        busy = true
        error = null
        job = scope.launch {
            try {
                var session = archive.session
                if (session != null && !sessionAlive(session)) {
                    resetExpired()
                    return@launch
                }
                if (session == null) {
                    val response = api.create()
                    if (token != generation || !isOwner()) return@launch
                    if (!response.isSuccessful || response.body() == null) {
                        handleError(response.code(), response.errorBody()?.string())
                        return@launch
                    }
                    session = response.body()!!
                    archive = archive.copy(session = session)
                    persist()
                }
                val request = pending ?: return@launch
                val response = api.send(session.id, request)
                if (token != generation || !isOwner()) return@launch
                val reply = response.body()
                if (!response.isSuccessful || reply == null) {
                    handleError(response.code(), response.errorBody()?.string())
                } else if (reply.sessionId != session.id || reply.version != request.version + 1) {
                    error = "Phản hồi không khớp phiên. Hãy bắt đầu cuộc trò chuyện mới."
                    pending = null
                    invalidateCards()
                } else {
                    if (reply.action !in setOf("RETRIEVE_FAQ", "RESPOND")) invalidateCards()
                    val expiry = minOf(clock() + 300, runCatching { Instant.parse(session.expiresAt).epochSecond }.getOrDefault(0))
                    messages = messages + ChatMessage(UUID.randomUUID().toString(), reply.message, cards = reply.cards, action = reply.action, validUntil = expiry)
                    archive = archive.copy(session = session.copy(version = reply.version))
                    pending = null
                }
                persist()
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                if (token == generation && isOwner()) error = "Không kết nối được trợ lý. Thử lại sẽ gửi đúng yêu cầu vừa rồi."
            } finally {
                if (token == generation) busy = false
            }
        }
    }
    private fun resetExpired() {
        newConversation()
        error = "Phiên đã hết hạn. Hãy gửi lại câu hỏi để bắt đầu phiên mới."
        persist()
    }
    private fun handleError(status: Int, body: String?) {
        val code = runCatching { Gson().fromJson(body, ChatError::class.java)?.error?.code }.getOrNull()
        when {
            status == 404 || code == "STALE_CONTEXT" -> { resetExpired(); return }
            code == "STALE_SUGGESTION" -> { pending = null; invalidateCards(); error = "Lịch đã thay đổi hoặc hết hạn. Hãy tìm lại lịch." }
            code == "REQUEST_ID_CONFLICT" -> { newConversation(); error = "Yêu cầu bị xung đột. Đã mở cuộc trò chuyện mới." }
            status == 401 || status == 403 -> { pending = null; invalidateCards(); error = "Phiên đăng nhập không có quyền truy cập. Vui lòng đăng nhập lại." }
            status == 429 || status >= 500 -> error = "Trợ lý đang bận hoặc chưa sẵn sàng. Bạn có thể thử lại."
            else -> { pending = null; invalidateCards(); error = "Không gửi được yêu cầu. Hãy bắt đầu cuộc trò chuyện mới." }
        }
        persist()
    }
}
