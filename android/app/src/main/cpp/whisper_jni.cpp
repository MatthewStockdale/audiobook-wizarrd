// Brücke zu whisper.cpp für Whisper.java: Modell laden, ein Stück Audio (16 kHz mono) in Wörter mit Zeiten umwandeln.
#include <jni.h>
#include <android/log.h>
#include <atomic>
#include <string>
#include "whisper.h"

namespace {
struct Handle {
    whisper_context *ctx;
    std::atomic<bool> abort{false};
};

bool aborted(void *user) { return static_cast<Handle *>(user)->abort.load(); }

void quiet(ggml_log_level level, const char *text, void *) {
    if (level >= GGML_LOG_LEVEL_WARN) __android_log_write(ANDROID_LOG_WARN, "abw-whisper", text);
}

void json_string(std::string &out, const char *s) {
    out += '"';
    for (const unsigned char *p = reinterpret_cast<const unsigned char *>(s); *p; ++p) {
        unsigned char c = *p;
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c < 0x20) out += ' ';
        else out += static_cast<char>(c);
    }
    out += '"';
}
}

extern "C" JNIEXPORT jlong JNICALL
Java_app_audiobookwizarrd_Whisper_nativeInit(JNIEnv *env, jclass, jstring path) {
    whisper_log_set(quiet, nullptr);
    const char *p = env->GetStringUTFChars(path, nullptr);
    whisper_context_params params = whisper_context_default_params();
    params.use_gpu = false;
    whisper_context *ctx = whisper_init_from_file_with_params(p, params);
    env->ReleaseStringUTFChars(path, p);
    if (!ctx) return 0;
    auto *h = new Handle();
    h->ctx = ctx;
    return reinterpret_cast<jlong>(h);
}

extern "C" JNIEXPORT void JNICALL
Java_app_audiobookwizarrd_Whisper_nativeAbort(JNIEnv *, jclass, jlong handle) {
    if (handle) reinterpret_cast<Handle *>(handle)->abort.store(true);
}

extern "C" JNIEXPORT void JNICALL
Java_app_audiobookwizarrd_Whisper_nativeFree(JNIEnv *, jclass, jlong handle) {
    if (!handle) return;
    auto *h = reinterpret_cast<Handle *>(handle);
    whisper_free(h->ctx);
    delete h;
}

// Ergebnis als JSON in UTF-8-Bytes (ein Token kann ein Zeichen teilen, das verträgt NewStringUTF nicht):
// [[start_ms, ende_ms, "wort"], ...], Zeiten ab Beginn des Stücks; null bei Abbruch oder Fehler.
extern "C" JNIEXPORT jbyteArray JNICALL
Java_app_audiobookwizarrd_Whisper_nativeTranscribe(JNIEnv *env, jclass, jlong handle, jfloatArray pcm, jstring lang, jint threads) {
    if (!handle) return nullptr;
    auto *h = reinterpret_cast<Handle *>(handle);
    h->abort.store(false);
    const char *language = env->GetStringUTFChars(lang, nullptr);
    std::string language_copy(language);
    env->ReleaseStringUTFChars(lang, language);

    whisper_full_params params = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    params.n_threads = threads;
    params.language = language_copy.c_str();
    params.translate = false;
    params.no_context = true;
    params.print_progress = false;
    params.print_realtime = false;
    params.print_special = false;
    params.print_timestamps = false;
    // Ein Segment je Wort: so trägt jedes Wort die Zeitstempel von whisper.cpp
    params.token_timestamps = true;
    params.max_len = 1;
    params.split_on_word = true;
    // Kein erneutes Dekodieren mit höherer Temperatur: kostet bei unsicheren Stellen ein Mehrfaches an Zeit,
    // und für das Wiederfinden im Buchtext genügt der erste Versuch
    params.temperature_inc = 0.0f;
    params.abort_callback = aborted;
    params.abort_callback_user_data = h;

    jsize n = env->GetArrayLength(pcm);
    jfloat *samples = env->GetFloatArrayElements(pcm, nullptr);
    int rc = whisper_full(h->ctx, params, samples, n);
    env->ReleaseFloatArrayElements(pcm, samples, JNI_ABORT);
    if (rc != 0 || h->abort.load()) return nullptr;

    std::string out = "[";
    int segments = whisper_full_n_segments(h->ctx);
    for (int i = 0; i < segments; ++i) {
        const char *text = whisper_full_get_segment_text(h->ctx, i);
        if (!text || !*text) continue;
        if (out.size() > 1) out += ',';
        out += '[';
        out += std::to_string(whisper_full_get_segment_t0(h->ctx, i) * 10);
        out += ',';
        out += std::to_string(whisper_full_get_segment_t1(h->ctx, i) * 10);
        out += ',';
        json_string(out, text);
        out += ']';
    }
    out += ']';
    jbyteArray bytes = env->NewByteArray(static_cast<jsize>(out.size()));
    if (bytes) env->SetByteArrayRegion(bytes, 0, static_cast<jsize>(out.size()), reinterpret_cast<const jbyte *>(out.data()));
    return bytes;
}
