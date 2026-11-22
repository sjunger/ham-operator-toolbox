// ftx-msg: Nachrichten packen/entpacken und Tonfolgen erzeugen -- für den
// Abgleich mit der Python-Referenz. Liest zeilenweise von stdin:
//
//   pack <TEXT>             -> 77 Bit als 0/1-Folge oder "ERR"
//   unpack <77 Bit>         -> text|kind|call_to|call_de|grid oder "ERR"
//   tones <FT8|FT4> <TEXT>  -> Tonfolge als Ziffern oder "ERR"
//   ptones <FT8|FT4> <77 Bit> -> Tonfolge zu einer Nutzlast
//
// Alle Zeilen teilen sich eine Streuwerttabelle, wie beim Empfang.

#include <iostream>
#include <string>

#include "ftx/encoder.h"
#include "ftx/message.h"

int main() {
    ftx::CallsignHashes hashes;
    std::string line;
    while (std::getline(std::cin, line)) {
        const size_t sp = line.find(' ');
        const std::string cmd = line.substr(0, sp);
        const std::string arg = sp == std::string::npos ? "" : line.substr(sp + 1);
        try {
            if (cmd == "pack") {
                const auto bits = ftx::pack(arg, &hashes);
                for (auto b : bits) std::cout << static_cast<int>(b);
                std::cout << "\n";
            } else if (cmd == "unpack") {
                ftx::Bits77 bits{};
                for (int i = 0; i < ftx::PAYLOAD_BITS; ++i) bits[i] = arg.at(i) == '1';
                const auto m = ftx::unpack(bits, hashes);
                std::cout << m.text << "|" << m.kind << "|" << m.call_to << "|" << m.call_de << "|" << m.grid << "\n";
            } else if (cmd == "tones") {
                const size_t sp2 = arg.find(' ');
                const ftx::Mode* mode = &ftx::get_mode(arg.substr(0, sp2));
                const auto tones = ftx::encoder::message_to_tones(arg.substr(sp2 + 1), *mode);
                for (int t : tones) std::cout << t;
                std::cout << "\n";
            } else if (cmd == "ptones") {
                const size_t sp2 = arg.find(' ');
                const ftx::Mode* mode = &ftx::get_mode(arg.substr(0, sp2));
                const std::string b = arg.substr(sp2 + 1);
                ftx::Bits77 bits{};
                for (int i = 0; i < ftx::PAYLOAD_BITS; ++i) bits[i] = b.at(i) == '1';
                for (int t : ftx::encoder::payload_to_tones(bits, *mode)) std::cout << t;
                std::cout << "\n";
            } else {
                std::cout << "ERR unbekannter Befehl\n";
            }
        } catch (const std::exception&) {
            std::cout << "ERR\n";
        }
    }
    return 0;
}
