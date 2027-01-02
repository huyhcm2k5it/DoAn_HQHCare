package com.umccare.feature.chat

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.google.gson.Gson
import java.util.UUID

interface ChatStore {
    fun load(): ChatArchive
    fun save(archive: ChatArchive)
}

data class ChatMessage(
    val id: String,
    val text: String,
    val fromUser: Boolean = false,
    val cards: List<ChatCard> = emptyList(),
    val action: String = "",
    val validUntil: Long = 0
)
data class ChatThread(
    val id: String,
    val createdAt: Long,
    val title: String,
    val messages: List<ChatMessage>,
    val session: ChatSession?,
    val pending: ChatTurn?
)
data class ChatArchive(
    val messages: List<ChatMessage> = emptyList(),
    val session: ChatSession? = null,
    val pending: ChatTurn? = null,
    val x: Float = 1f,
    val y: Float = 1f,
    val threadId: String = UUID.randomUUID().toString(),
    val createdAt: Long = System.currentTimeMillis(),
    val archivedThreads: List<ChatThread> = emptyList()
)

class EncryptedChatStore(context: Context, private val owner: String) : ChatStore {
    private val gson = Gson()
    private val prefs: SharedPreferences = EncryptedSharedPreferences.create(
        context.applicationContext, "hqh_chat_history",
        MasterKey.Builder(context.applicationContext).setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build(),
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
    )
    override fun load(): ChatArchive = runCatching {
        prefs.getString(owner, null)?.let { gson.fromJson(it, ChatArchive::class.java) }
    }.getOrNull() ?: ChatArchive()
    override fun save(archive: ChatArchive) {
        prefs.edit().putString(owner, gson.toJson(archive)).apply()
    }
}

class MemoryChatStore : ChatStore {
    private var archive = ChatArchive()
    override fun load() = archive
    override fun save(archive: ChatArchive) { this.archive = archive }
}
