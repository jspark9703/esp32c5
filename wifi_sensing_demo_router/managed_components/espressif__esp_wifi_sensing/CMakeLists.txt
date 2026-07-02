if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/esp_wifi_sensing.c")
    set(sources "src/esp_wifi_sensing.c")
else()
    set(sources "")
endif()

idf_component_register(SRCS "${sources}"
                       INCLUDE_DIRS "include"
                       REQUIRES esp_wifi esp_timer esp-radar nvs_flash)

if(NOT EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/esp_wifi_sensing.c")
    idf_build_get_property(_all_components BUILD_COMPONENTS)
    set(_radar_req esp-radar)
    foreach(_c IN LISTS _all_components)
        if(_c STREQUAL "esp-radar" OR _c MATCHES "(/|__)esp-radar$")
            set(_radar_req ${_c})
            break()
        endif()
    endforeach()

    add_prebuilt_library(esp_wifi_sensing_lib
        "${CMAKE_CURRENT_SOURCE_DIR}/${IDF_VERSION_MAJOR}.${IDF_VERSION_MINOR}/${CONFIG_IDF_TARGET}/libesp_wifi_sensing.a"
        REQUIRES ${_radar_req} esp_wifi esp_timer nvs_flash)
    target_include_directories(${COMPONENT_LIB} INTERFACE "${CMAKE_CURRENT_SOURCE_DIR}/include")
    target_link_libraries(${COMPONENT_LIB} INTERFACE esp_wifi_sensing_lib)
else()
    message(STATUS "Building esp_wifi_sensing")
    include(package_manager)
    cu_pkg_define_version(${CMAKE_CURRENT_LIST_DIR})
    message(STATUS "Using local esp_wifi_sensing library")
    target_compile_options(${COMPONENT_LIB} PRIVATE -DLOG_LOCAL_LEVEL=ESP_LOG_DEBUG "-Wno-format")
endif()
