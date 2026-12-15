#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <vector>

namespace arcade {

// Stable identifiers, not claims of supported hardware.
enum class System : std::uint16_t {
    diagnostic = 1, neo_geo = 2, cps1 = 3, cps2 = 4, cps3 = 5
};

struct CoreInfo {
    System system;
    const char* id;
    const char* name;
    bool available;
};

const std::array<CoreInfo, 5>& core_catalog() noexcept;
const CoreInfo* find_core(const char* id) noexcept;

constexpr std::size_t max_players = 4;
// Host input bit layout, not an arcade board's electrical input map.
enum Button : std::uint16_t {
    up = 1u << 0, down = 1u << 1, left = 1u << 2, right = 1u << 3,
    action1 = 1u << 4, action2 = 1u << 5, action3 = 1u << 6,
    action4 = 1u << 7, action5 = 1u << 8, action6 = 1u << 9,
    start = 1u << 10, coin = 1u << 11
};
constexpr std::uint16_t valid_buttons = 0x0fff;

struct FrameInput {
    std::array<std::uint16_t, max_players> players{};
};

struct FrameRate {
    // Frames per second as a rational; no floating point clock in core state.
    std::uint32_t numerator;
    std::uint32_t denominator;
};

using State = std::vector<std::uint8_t>;

class Core {
public:
    virtual ~Core() = default;
    virtual System system() const noexcept = 0;
    virtual FrameRate frame_rate() const noexcept = 0;
    virtual std::uint64_t frame() const noexcept = 0;
    virtual void reset() noexcept = 0;
    // Exactly one emulated frame. Invalid input must not change state.
    virtual void step(const FrameInput& input) = 0;
    virtual State save_state() const = 0;
    // Reject an invalid/incompatible snapshot without changing current state.
    virtual void load_state(const State& state) = 0;
};

// Returns null for planned/unknown cores. Never silently substitutes another core.
std::unique_ptr<Core> create_core(System system);
// Non-cryptographic diagnostic fingerprint, not a ROM identity or security check.
std::uint64_t state_fingerprint(const State& state) noexcept;

// Original ROM-free input script for deterministic conformance tests.
FrameInput diagnostic_input(std::uint64_t frame) noexcept;

} // namespace arcade
