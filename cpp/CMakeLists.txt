cmake_minimum_required(VERSION 3.18)
project(backtest_engine CXX)

if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(Python REQUIRED COMPONENTS Interpreter Development.Module)

# PyTorch, which this project already needs, ships the pybind11 headers. Found without importing it.
execute_process(
  COMMAND ${Python_EXECUTABLE} -c
          "import importlib.util as u, os; print(os.path.join(os.path.dirname(u.find_spec('torch').origin), 'include'))"
  OUTPUT_VARIABLE PYBIND11_HEADERS OUTPUT_STRIP_TRAILING_WHITESPACE COMMAND_ERROR_IS_FATAL ANY)

Python_add_library(backtest_engine MODULE WITH_SOABI bindings.cpp)
target_compile_features(backtest_engine PRIVATE cxx_std_17)
target_compile_options(backtest_engine PRIVATE -Wall -Wextra -fvisibility=hidden)
target_include_directories(backtest_engine SYSTEM PRIVATE ${PYBIND11_HEADERS})
# Next to the sources, so Python imports it as cpp.backtest_engine.
set_target_properties(backtest_engine PROPERTIES LIBRARY_OUTPUT_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR})
