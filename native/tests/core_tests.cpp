#include "arcade/core.hpp"

#include <algorithm>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

namespace {
using namespace arcade;

void check(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

template<class Error, class Action>
void reject(Action action, const char* message) {
    try { action(); }
    catch (const Error&) { return; }
    throw std::runtime_error(message);
}

void run(Core& core, std::uint64_t until) {
    while (core.frame() < until) core.step(diagnostic_input(core.frame()));
}

// An independently calculated golden fixture, not a platform-native struct dump.
const State golden_120 = {
    0x41,0x47,0x53,0x54,0x01,0x00,0x01,0x00,0x1c,0x00,0x00,0x00,
    0x78,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x15,0x9a,0x7b,0xc0,
    0xe3,0x89,0x60,0x3c,0xa3,0x8e,0xdc,0x8b,0xa3,0x1c,0xc7,0x7e,
    0x63,0x39,0x7c,0x55
};

void catalog_test() {
    check(core_catalog().size() == 5, "Unexpected catalog size");
    for (const auto& entry : core_catalog()) {
        check(find_core(entry.id) == &entry, "Catalog lookup failed");
        auto core = create_core(entry.system);
        check(static_cast<bool>(core) == entry.available, "Incorrect availability");
        if (core) check(core->system() == entry.system, "Wrong core created");
    }
    check(find_core("missing") == nullptr, "Unknown text id appeared");
    check(find_core(nullptr) == nullptr, "Null lookup did not fail");
    check(!create_core(static_cast<System>(999)), "Unknown system was accepted");
}

void golden_test() {
    auto core = create_core(System::diagnostic);
    const auto rate = core->frame_rate();
    check(rate.numerator == 60 && rate.denominator == 1, "Unexpected diagnostic rate");
    run(*core, 120);
    check(core->frame() == 120, "Incorrect frame boundary");
    check(core->save_state() == golden_120, "Noncanonical state encoding or execution drift");
    check(state_fingerprint(core->save_state()) == 0xf4f2b2446c3c0243ull,
          "Unexpected state fingerprint");
}

void reset_test() {
    auto core = create_core(System::diagnostic);
    auto reference = create_core(System::diagnostic);
    run(*core, 1000);
    core->reset();
    check(core->save_state() == reference->save_state(), "Reset not complete");
    run(*core, 1000);
    run(*reference, 1000);
    check(core->save_state() == reference->save_state(), "Reset execution not deterministic");
}

void roundtrip_test() {
    auto a = create_core(System::diagnostic);
    auto b = create_core(System::diagnostic);
    run(*a, 77);
    b->load_state(a->save_state());
    check(b->frame() == 77, "Snapshot lost frame index");
    check(a->save_state() == b->save_state(), "Round trip changed state");
    run(*a, 512);
    run(*b, 512);
    check(a->save_state() == b->save_state(), "Execution diverged after restore");
}

void rollback_test() {
    auto predicted = create_core(System::diagnostic);
    auto confirmed = create_core(System::diagnostic);
    run(*predicted, 20);
    auto checkpoint = predicted->save_state();
    // Simulate late player-two input over 30 frames; other inputs remain correct.
    while (predicted->frame() < 50) {
        auto input = diagnostic_input(predicted->frame());
        input.players[1] ^= Button::action1;
        predicted->step(input);
    }
    run(*confirmed, 50);
    check(predicted->save_state() != confirmed->save_state(), "Prediction error was not observable");
    predicted->load_state(checkpoint);
    run(*predicted, 50);
    check(predicted->save_state() == confirmed->save_state(), "Rollback and replay diverged");
}

void reject_bad_snapshots_test() {
    auto core = create_core(System::diagnostic);
    run(*core, 12);
    const auto original = core->save_state();
    auto invalid = [&](const State& state) {
        reject<std::invalid_argument>([&] { core->load_state(state); }, "Malformed state accepted");
        check(core->save_state() == original, "Rejected snapshot mutated live state");
    };
    invalid({});
    for (std::size_t n = 0; n < original.size(); ++n) {
        invalid(State(original.begin(), original.begin() + n));
    }
    auto state = original;
    state.push_back(0);
    invalid(state);
    for (std::size_t offset : {0u, 4u, 6u, 8u}) {
        state = original;
        state[offset] ^= 0x01;
        invalid(state);
    }
    state = original;
    std::fill(state.begin() + 20, state.begin() + 24, 0);
    invalid(state);
}

void input_test() {
    auto core = create_core(System::diagnostic);
    run(*core, 11);
    const auto original = core->save_state();
    for (std::size_t player = 0; player < max_players; ++player) {
        auto input = diagnostic_input(core->frame());
        input.players[player] |= 0x8000;
        reject<std::invalid_argument>([&] { core->step(input); }, "Unknown input accepted");
        check(core->save_state() == original, "Rejected input mutated state");
    }
}

void player_test() {
    auto reference = create_core(System::diagnostic);
    reference->step(FrameInput{});
    for (std::size_t player = 0; player < max_players; ++player) {
        auto core = create_core(System::diagnostic);
        FrameInput input{};
        input.players[player] = Button::action6;
        core->step(input);
        const auto actual = core->save_state();
        const auto base = reference->save_state();
        check(actual != base, "Player input was ignored");
        for (std::size_t other = 0; other < max_players; ++other) {
            if (other == player) continue;
            const auto offset = 24 + 4 * other;
            check(std::equal(actual.begin() + offset, actual.begin() + offset + 4,
                             base.begin() + offset), "Player input affected a different lane");
        }
    }
}

void overflow_test() {
    auto core = create_core(System::diagnostic);
    auto state = core->save_state();
    std::fill(state.begin() + 12, state.begin() + 20, 0xff);
    core->load_state(state);
    check(core->frame() == std::numeric_limits<std::uint64_t>::max(), "Frame limit not restored");
    reject<std::overflow_error>([&] { core->step(FrameInput{}); }, "Frame wrapped");
    check(core->save_state() == state, "Overflow mutated state");
}
} // namespace

int main() {
    struct Test { const char* name; void (*run)(); };
    const Test tests[] = {
        {"core catalog and unsupported systems", catalog_test},
        {"golden state and fingerprint", golden_test},
        {"complete deterministic reset", reset_test},
        {"snapshot round trip and continuation", roundtrip_test},
        {"late-input rollback and replay", rollback_test},
        {"transactional malformed snapshot rejection", reject_bad_snapshots_test},
        {"transactional invalid input rejection", input_test},
        {"four distinct input lanes", player_test},
        {"frame overflow protection", overflow_test}
    };
    int failures = 0;
    for (const auto& test : tests) {
        try { test.run(); std::cout << "PASS: " << test.name << '\n'; }
        catch (const std::exception& error) {
            ++failures;
            std::cerr << "FAIL: " << test.name << ": " << error.what() << '\n';
        }
    }
    std::cout << (sizeof(tests) / sizeof(tests[0]) - failures)
              << "/" << sizeof(tests) / sizeof(tests[0]) << " native tests passed.\n";
    return failures ? 1 : 0;
}
