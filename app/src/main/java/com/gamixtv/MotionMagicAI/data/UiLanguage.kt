package com.gamixtv.MotionMagicAI.data

enum class UiLanguage(val code: String, val label: String) {
    AUTOMATIC("auto", "Automatic"), ENGLISH("en", "English"), HINDI("hi", "हिन्दी"), TAMIL("ta", "தமிழ்"), TELUGU("te", "తెలుగు");
    companion object {
        fun supported(code: String) = entries.firstOrNull { it.code == code }
    }
}
