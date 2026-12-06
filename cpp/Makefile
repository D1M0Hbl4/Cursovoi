CXX ?= c++
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra -Wpedantic
INC := -Iinclude
SRC := src/imu_noise_monitor.cpp src/innovation_monitor.cpp

.PHONY: all test run clean

all: build/test_imu_quality build/demo

build/test_imu_quality: tests/test_main.cpp $(SRC)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(INC) $^ -o $@

build/demo: demo/demo.cpp $(SRC)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(INC) $^ -o $@

test: build/test_imu_quality
	./build/test_imu_quality

run: build/demo
	./build/demo

clean:
	rm -rf build
