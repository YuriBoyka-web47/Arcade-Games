#include "arcade/core.hpp"

#include <iomanip>
#include <iostream>
#include <string>

int main(int argc, char** argv) {
    if (argc == 2 && std::string(argv[1]) == "--list-cores") {
        for (const auto& item : arcade::core_catalog()) {
            std::cout << item.id << " - " << item.name
                      << (item.available ? " [available]" : " [planned]") << '\n';
        }
        return 0;
    }
    if (argc == 2 && std::string(argv[1]) == "--diagnostic") {
        auto core = arcade::create_core(arcade::System::diagnostic);
        for (std::uint64_t frame = 0; frame < 120; ++frame) {
            core->step(arcade::diagnostic_input(frame));
        }
        std::cout << "Arcade Games native diagnostic (no game ROM)\n"
                  << "Frames: " << core->frame() << "\nState fingerprint: "
                  << std::hex << std::setfill('0') << std::setw(16)
                  << arcade::state_fingerprint(core->save_state()) << '\n';
        return 0;
    }
    std::cerr << "Usage: arcade-engine --list-cores | --diagnostic\n"
              << "Hardware cores are not implemented yet.\n";
    return 2;
}
