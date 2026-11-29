# Spracherkennung im Gerät für das Mitlesen: whisper.cpp, fest auf eine Version mit Prüfsumme.
cmake_minimum_required(VERSION 3.22)
project(abwwhisper C CXX)

# Keine Pfade des Build-Rechners in der Bibliothek (__FILE__ in Assertions von ggml/whisper)
add_compile_options("-ffile-prefix-map=${CMAKE_BINARY_DIR}=." "-ffile-prefix-map=${CMAKE_SOURCE_DIR}=.")

include(FetchContent)
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(WHISPER_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(WHISPER_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(WHISPER_BUILD_SERVER OFF CACHE BOOL "" FORCE)
set(GGML_NATIVE OFF CACHE BOOL "" FORCE)
set(GGML_OPENMP OFF CACHE BOOL "" FORCE)
# Kerne ab ARMv8.2 (Smartphones etwa ab 2018); die App prüft die CPU vor dem Laden
set(GGML_CPU_ARM_ARCH "armv8.2-a+dotprod+fp16" CACHE STRING "" FORCE)

FetchContent_Declare(whisper
    URL https://github.com/ggml-org/whisper.cpp/archive/refs/tags/v1.9.5.tar.gz
    URL_HASH SHA256=ff1a9053feb509ff9d7729703355541ae9690073a6b1c40eb692c962e0dc1720)
FetchContent_MakeAvailable(whisper)

add_library(abwwhisper SHARED whisper_jni.cpp)
target_compile_options(abwwhisper PRIVATE -O3 -fvisibility=hidden)
target_link_options(abwwhisper PRIVATE -Wl,--gc-sections -Wl,--exclude-libs,ALL)
target_link_libraries(abwwhisper whisper log)
