# KLayout's database engine as a single Python extension for Android.
#
# The PyPI package is a set of shared libraries that load each other and look for their
# plugins on disk. Here everything the app needs is in one file, klayout/tlcore: tl, gsi,
# db, lib (library "Basic", with the TEXT PCell), pya, the GDS2, OASIS, DXF, CIF and Gerber plugins, and the
# layout view with its editing tools and rulers (laybasic, layview, edt, ant, img), which
# KLayout can build without Qt. There is no network (curl) or png code. Run it with build.py.
cmake_minimum_required(VERSION 3.22)
project(klayout_android C CXX)

foreach(var KLAYOUT_SRC EXPAT_SRC PYTHON_INCLUDE PYTHON_LIB KLAYOUT_VERSION)
  if(NOT DEFINED ${var})
    message(FATAL_ERROR "${var} is not set")
  endif()
endforeach()
string(REGEX MATCH "^([0-9]+)\\.([0-9]+)" _ "${KLAYOUT_VERSION}")

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

add_library(expat STATIC ${EXPAT_SRC}/lib/xmlparse.c ${EXPAT_SRC}/lib/xmlrole.c ${EXPAT_SRC}/lib/xmltok.c
  ${EXPAT_SRC}/lib/xcs.c ${EXPAT_SRC}/lib/random_arc4random_buf.c)
target_include_directories(expat PUBLIC ${EXPAT_SRC}/lib PRIVATE ${CMAKE_CURRENT_BINARY_DIR}/expat)
# The definitions below replace the header that expat's own build generates
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/expat/expat_config.h "")
target_compile_definitions(expat PRIVATE HAVE_ARC4RANDOM_BUF XML_GE=1 XML_DTD XML_NS XML_CONTEXT_BYTES=1024)

# The order matters: it is the order in which static objects are created
set(sources)
foreach(dir tl/tl gsi/gsi db/db lib/lib pya/pya
            plugins/streamers/gds2/db_plugin plugins/streamers/gds2/db_plugin/contrib
            plugins/streamers/oasis/db_plugin plugins/streamers/dxf/db_plugin plugins/streamers/cif/db_plugin
            plugins/streamers/pcb/db_plugin
            rbastub rdb/rdb lym/lym laybasic/laybasic layview/layview ant/ant edt/edt img/img
            pymod/tl pymod/db pymod/lib pymod/rdb pymod/lay)
  file(GLOB files ${KLAYOUT_SRC}/src/${dir}/*.cc)
  if(NOT files)
    message(FATAL_ERROR "No sources in ${dir}")
  endif()
  list(APPEND sources ${files})
endforeach()
list(FILTER sources EXCLUDE REGEX "/tlWebDAV\\.cc$")  # needs curl
# Its header defines a variable that would exist twice in a single library: skips the header here
set_source_files_properties(${KLAYOUT_SRC}/src/lib/lib/libForceLink.cc PROPERTIES COMPILE_DEFINITIONS HDR_libForceLink)

add_library(tlcore MODULE ${sources})
set_target_properties(tlcore PROPERTIES PREFIX "")
set(src ${KLAYOUT_SRC}/src)
target_include_directories(tlcore PRIVATE
  ${src}/tl/tl ${src}/gsi/gsi ${src}/db/db ${src}/lib/lib ${src}/pya/pya ${src}/rbastub ${src}/rdb/rdb ${src}/lym/lym
  ${src}/laybasic/laybasic ${src}/layview/layview ${src}/ant/ant ${src}/edt/edt ${src}/img/img ${src}/plugins/common ${src}/version
  ${src}/plugins/streamers/gds2/db_plugin ${src}/plugins/streamers/oasis/db_plugin ${PYTHON_INCLUDE})
target_compile_definitions(tlcore PRIVATE
  HAVE_EXPAT=1 GSI_ALIAS_INSPECT=1 KLAYOUT_VERSION=${KLAYOUT_VERSION}
  KLAYOUT_MAJOR_VERSION=${CMAKE_MATCH_1} KLAYOUT_MINOR_VERSION=${CMAKE_MATCH_2}
  MAKE_TL_LIBRARY MAKE_GSI_LIBRARY MAKE_DB_LIBRARY MAKE_LIB_LIBRARY MAKE_PYA_LIBRARY MAKE_DB_PLUGIN_LIBRARY
  MAKE_RBA_LIBRARY MAKE_RDB_LIBRARY MAKE_LYM_LIBRARY MAKE_LAYBASIC_LIBRARY MAKE_LAYVIEW_LIBRARY MAKE_ANT_LIBRARY MAKE_EDT_LIBRARY
  MAKE_IMG_LIBRARY)
target_compile_options(tlcore PRIVATE -w)
target_link_libraries(tlcore PRIVATE expat z log ${PYTHON_LIB})
target_link_options(tlcore PRIVATE -Wl,--no-undefined -Wl,-z,max-page-size=16384)
