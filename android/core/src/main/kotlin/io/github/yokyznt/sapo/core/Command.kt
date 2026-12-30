package io.github.yokyznt.sapo.core

sealed interface Command {
    data class Call(val who: String) : Command
    data class Sms(val who: String, val text: String) : Command
    data class WhatsApp(val who: String, val text: String) : Command
    data class OpenApp(val name: String) : Command
    data class Alarm(val hour: Int, val minute: Int, val label: String?) : Command
    data class Timer(val seconds: Int) : Command
    data class Torch(val on: Boolean) : Command
    data class Volume(val level: Int?) : Command {
        companion object {
            const val UP = 101
            const val DOWN = -1
        }
    }
    data class Settings(val panel: String) : Command
    data object Time : Command
    data object Battery : Command
    data class Pc(val text: String) : Command
    data class Chat(val text: String) : Command
    data class Screen(val action: String) : Command {
        companion object {
            const val BACK = "back"
            const val HOME = "home"
            const val RECENTS = "recents"
            const val NOTIFICATIONS = "notifications"
            const val QUICK = "quick"
            const val SCREENSHOT = "screenshot"
            const val LOCK = "lock"
        }
    }
    data class Tap(val target: String) : Command
    data class Scroll(val down: Boolean) : Command
    data class Type(val text: String) : Command
    data object ReadScreen : Command
    data class Agent(val goal: String) : Command
    data class Draft(val who: String, val topic: String, val sms: Boolean) : Command
    data class Music(val what: String) : Command
    data class Media(val action: String) : Command {
        companion object {
            const val PLAY = "play"
            const val PAUSE = "pause"
            const val NEXT = "next"
            const val PREVIOUS = "previous"
        }
    }
    data class ReadChats(val who: String?, val on: Boolean) : Command
    data object Hush : Command
    data class AutoReply(val who: String, val on: Boolean, val always: Boolean = false) : Command
    data class Suggest(val who: String) : Command
    data class Reply(val chat: String, val text: String) : Command
    data object Answered : Command
    data object Date : Command
    data class Chance(val low: Int, val high: Int) : Command
    data object Storage : Command
    data object Song : Command
    data class Note(val text: String) : Command
    data class Notes(val dropLast: Boolean) : Command
    data class Remind(val text: String, val at: java.time.LocalDateTime?) : Command
    data class Reminders(val clear: Boolean) : Command
    data object Missed : Command
    data class Said(val who: String) : Command
    data class Weather(val city: String, val tomorrow: Boolean) : Command
    data class Lookup(val what: String) : Command
    data class Used(val app: String) : Command
}
