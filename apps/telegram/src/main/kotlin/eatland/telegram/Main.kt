package eatland.telegram

import java.net.URI
import kotlin.system.exitProcess

internal fun publicOrigin(value: String?): URI? {
    if (value.isNullOrEmpty()) return null
    val uri = URI.create(value)
    require(uri.scheme == "https" && uri.host != null && uri.userInfo == null &&
        uri.query == null && uri.fragment == null && uri.path in listOf("", "/"))
    return uri
}

fun main(args: Array<String>) {
    if (!args.contentEquals(arrayOf("--check"))) {
        System.err.println("Usage: eatland-telegram --check")
        exitProcess(2)
    }
    try {
        val origin = publicOrigin(System.getenv("EATLAND_API_ORIGIN"))
        if (origin == null) {
            println("Telegram check passed, API origin absent.")
        } else {
            TelegramPublicApi(origin).use {
                println("Telegram check passed, HTTPS API origin configured.")
            }
        }
    } catch (_: IllegalArgumentException) {
        System.err.println("Invalid HTTPS API origin.")
        exitProcess(1)
    }
}
