cmake_minimum_required(VERSION 3.24)
project(WhatsAppVaultStudio VERSION 3.5.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTORCC ON)
set(CMAKE_AUTOUIC ON)

find_package(Qt6 REQUIRED COMPONENTS Widgets)
find_package(OpenSSL REQUIRED)
find_package(ZLIB REQUIRED)
find_package(SQLite3 REQUIRED)
find_package(nlohmann_json REQUIRED)

set(SOURCES
    src/main.cpp
    src/trace_logger.cpp
    src/db_guard.cpp
    src/crypt15_decrypt.cpp
    src/gdrive_client.cpp
    src/vault_engine.cpp
    src/main_window.cpp
    resources/app_resources.qrc
)

if(WIN32)
    list(APPEND SOURCES resources/app_icon.rc)
endif()

add_executable(WhatsAppVaultStudio WIN32 ${SOURCES})

target_include_directories(WhatsAppVaultStudio PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)

target_link_libraries(WhatsAppVaultStudio PRIVATE
    Qt6::Widgets
    OpenSSL::Crypto
    ZLIB::ZLIB
    SQLite::SQLite3
    nlohmann_json::nlohmann_json
)

if(WIN32)
    target_link_libraries(WhatsAppVaultStudio PRIVATE
        winhttp
        ws2_32
        shell32
        advapi32
        ole32
        comctl32
    )
endif()

if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(WhatsAppVaultStudio PRIVATE -O2 -Wall -Wextra -Wno-unused-parameter)
endif()
