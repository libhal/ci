#!/bin/bash

# # Use defaults
# ./baremetal_package.sh
#
# # Specify custom values
# ./baremetal_package.sh --dir ./myproject --version 1.2.3 --compiler-profile hal/tc/gcc --arch-list cortex-m0,cortex-m3,cortex-m4
#
# # Just change architecture list
# ./baremetal_package.sh --arch-list cortex-m0,cortex-m1,cortex-m3
#
# # Only build MinSizeRel
# ./baremetal_package.sh --build-types MinSizeRel

# Exit script on any error
set -e
set -x

# Default values
DIR="."
VERSION="latest"
COMPILER_PROFILE="hal/tc/llvm"
ARCH_LIST=("cortex-m3")
BUILD_TYPES=("Debug" "MinSizeRel" "Release")
CONAN_VERSION=2.23.0
EXTRA_CONAN_ARGS=""

# Parse command line arguments
while [[ $# -gt 0 ]]; do
  case $1 in
    --dir)
      DIR="$2"
      shift 2
      ;;
    --version)
      VERSION="$2"
      shift 2
      ;;
    --compiler-profile)
      COMPILER_PROFILE="$2"
      shift 2
      ;;
    --conan-version)
      CONAN_VERSION="$2"
      shift 2
      ;;
    --arch-list)
      IFS=',' read -ra ARCH_LIST <<< "$2"
      shift 2
      ;;
    --build-types)
      IFS=',' read -ra BUILD_TYPES <<< "$2"
      shift 2
      ;;
    --extra-conan-args)
      EXTRA_CONAN_ARGS="$2"
      shift 2
      ;;
    *)
      echo "Unknown option: $1"
      echo "Usage: $0 [--dir DIR] [--version VERSION] [--compiler-profile PROFILE] [--conan-version VERSION] [--arch-list ARCH1,ARCH2,...] [--build-types TYPE1,TYPE2,...] [--extra-conan-args ARGS]"
      exit 1
      ;;
  esac
done

# Log configuration
echo "========================================"
echo "Baremetal Package Build Configuration"
echo "========================================"
echo "DIR:              $DIR"
echo "VERSION:          $VERSION"
echo "COMPILER_PROFILE: $COMPILER_PROFILE"
echo "CONAN_VERSION:    $CONAN_VERSION"
echo "ARCH_LIST:        ${ARCH_LIST[*]}"
echo "BUILD_TYPES:      ${BUILD_TYPES[*]}"
echo "EXTRA_CONAN_ARGS: $EXTRA_CONAN_ARGS"
echo "========================================"

# Setup conan & libhal
echo "::group::Set up Conan >= $CONAN_VERSION"
pipx install "conan>=$CONAN_VERSION"
conan config install https://github.com/libhal/conan-config2.git
conan hal setup
echo "::endgroup::"

# Loop over architectures and build types. Only the first package runs the
# test_package: it rebuilds every imported C++ module just to link one small
# program, which roughly doubles the cost of each package, and linking against
# the other architectures adds little.
#
# Each package gets its own collapsible group in the GitHub Actions log. If a
# package fails, close its group and report the failure as an error, so the
# error is not hidden inside a collapsed group.
TEST_FOLDER_ARGS=()
for ARCH in "${ARCH_LIST[@]}"; do
  for BUILD_TYPE in "${BUILD_TYPES[@]}"; do
    echo "::group::$COMPILER_PROFILE / $ARCH / $BUILD_TYPE"
    if ! conan create $DIR -s:h build_type=$BUILD_TYPE -s:h os=baremetal -s:h arch=$ARCH --version $VERSION -pr:h $COMPILER_PROFILE --build=missing "${TEST_FOLDER_ARGS[@]}" $EXTRA_CONAN_ARGS; then
      echo "::endgroup::"
      echo "::error::Package failed: $COMPILER_PROFILE / $ARCH / $BUILD_TYPE"
      exit 1
    fi
    echo "::endgroup::"
    TEST_FOLDER_ARGS=(--test-folder "")
  done
done
