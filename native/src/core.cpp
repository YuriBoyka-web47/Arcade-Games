#include "arcade/core.hpp"

#include <algorithm>
#include <cstring>
#include <limits>
#include <stdexcept>

namespace arcade {
namespace {

constexpr std::array<CoreInfo, 5> catalog{{
    {System::diagnostic, "diagnostic", "Original diagnostic board (no ROM)", true},
    {System::neo_geo, "neo-geo", "Neo Geo MVS/AES", false},
    {System::cps1, "cps-1", "Capcom CPS-1", false},
    {System::cps2, "cps-2", "Capcom CPS-2", false},
    {System::cps3, "cps-3", "Capcom CPS-3", false},
}};

constexpr std::array<std::uint8_t, 4> magic{{'A', 'G', 'S', 'T'}};
constexpr std::uint16_t format_version = 1;
constexpr std::uint32_t payload_size = 8 + 4 + 4 * max_players;
constexpr std::size_t header_size = 12;
constexpr std::uint32_t initial_random = 0x6d2b79f5u;

void append_le(State& out, std::uint64_t value, unsigned bytes) {
    for (unsigned i = 0; i < bytes; ++i) {
        out.push_back(static_cast<std::uint8_t>(value & 0xffu));
        value >>= 8;
    }
}

std::uint64_t read_le(const State& in, std::size_t& offset, unsigned bytes) {
    std::uint64_t value = 0;
    for (unsigned i = 0; i < bytes; ++i) {
        value |= static_cast<std::uint64_t>(in.at(offset++)) << (8u * i);
    }
    return value;
}

std::uint32_t next_random(std::uint32_t x) noexcept {
    x ^= x << 13u;
    x ^= x >> 17u;
    x ^= x << 5u;
    return x;
}

// Synthetic board for testing the core contract. No existing game code or assets.
class DiagnosticCore final : public Core {
public:
    System system() const noexcept override { return System::diagnostic; }
    FrameRate frame_rate() const noexcept override { return {60, 1}; }
    std::uint64_t frame() const noexcept override { return frame_; }

    void reset() noexcept override {
        frame_ = 0;
        random_ = initial_random;
        lanes_.fill(0);
    }

    void step(const FrameInput& input) override {
        for (auto bits : input.players) {
            if (bits & ~valid_buttons) {
                throw std::invalid_argument("Unknown input bit");
            }
        }
        if (frame_ == std::numeric_limits<std::uint64_t>::max()) {
            throw std::overflow_error("Frame counter exhausted");
        }
        // All operations are fixed-width, integer and deliberately wrap unsigned.
        // No external randomness, wall clock, threads or host-dependent state.
        random_ = next_random(random_);
        for (std::size_t i = 0; i < lanes_.size(); ++i) {
            const auto bits = static_cast<std::uint32_t>(input.players[i]);
            lanes_[i] = lanes_[i] * 33u + random_ + bits
                        + static_cast<std::uint32_t>(i);
        }
        ++frame_;
    }

    State save_state() const override {
        State out;
        out.reserve(header_size + payload_size);
        out.insert(out.end(), magic.begin(), magic.end());
        append_le(out, format_version, 2);
        append_le(out, static_cast<std::uint16_t>(system()), 2);
        append_le(out, payload_size, 4);
        append_le(out, frame_, 8);
        append_le(out, random_, 4);
        for (auto lane : lanes_) append_le(out, lane, 4);
        return out;
    }

    void load_state(const State& state) override {
        if (state.size() != header_size + payload_size ||
            !std::equal(magic.begin(), magic.end(), state.begin())) {
            throw std::invalid_argument("Invalid snapshot size or signature");
        }
        std::size_t offset = 4;
        if (read_le(state, offset, 2) != format_version ||
            read_le(state, offset, 2) != static_cast<std::uint16_t>(system()) ||
            read_le(state, offset, 4) != payload_size) {
            throw std::invalid_argument("Incompatible snapshot schema or core");
        }
        const auto new_frame = read_le(state, offset, 8);
        const auto new_random = static_cast<std::uint32_t>(read_le(state, offset, 4));
        if (new_random == 0) throw std::invalid_argument("Invalid random state");
        std::array<std::uint32_t, max_players> new_lanes{};
        for (auto& lane : new_lanes) {
            lane = static_cast<std::uint32_t>(read_le(state, offset, 4));
        }
        // Apply only after all validation. Snapshot includes every mutable field.
        frame_ = new_frame;
        random_ = new_random;
        lanes_ = new_lanes;
    }

private:
    std::uint64_t frame_ = 0;
    std::uint32_t random_ = initial_random;
    std::array<std::uint32_t, max_players> lanes_{};
};

} // namespace

const std::array<CoreInfo, 5>& core_catalog() noexcept { return catalog; }

const CoreInfo* find_core(const char* id) noexcept {
    if (!id) return nullptr;
    for (const auto& item : catalog) {
        if (std::strcmp(item.id, id) == 0) return &item;
    }
    return nullptr;
}

std::unique_ptr<Core> create_core(System system) {
    if (system == System::diagnostic) return std::make_unique<DiagnosticCore>();
    return nullptr;
}

std::uint64_t state_fingerprint(const State& state) noexcept {
    std::uint64_t hash = 14695981039346656037ull;
    for (auto byte : state) {
        hash ^= byte;
        hash *= 1099511628211ull;
    }
    return hash;
}

FrameInput diagnostic_input(std::uint64_t frame) noexcept {
    FrameInput input{};
    for (std::size_t i = 0; i < input.players.size(); ++i) {
        const std::uint64_t value = (frame * 17u + i * 113u) ^ (frame >> 2u);
        input.players[i] = static_cast<std::uint16_t>(value & valid_buttons);
    }
    return input;
}

} // namespace arcade
