/* CRC-13 (Polynom 0x15D7) wie boost::augmented_crc<13, 0x15D7> in WSJT-X lib/crc13.cpp, ohne Boost.
 * Augmentierte CRC: Register 0, Bits MSB zuerst durchschieben, keine Spiegelung, kein Schluss-XOR. */
#include <stdbool.h>

short crc13(unsigned char const *data, int length)
{
    unsigned reg = 0;
    for (int i = 0; i < length; i++) {
        for (int b = 7; b >= 0; b--) {
            unsigned oben = (reg >> 12) & 1u;
            reg = ((reg << 1) | ((data[i] >> b) & 1u)) & 0x1FFFu;
            if (oben)
                reg ^= 0x15D7u & 0x1FFFu;
        }
    }
    return (short)reg;
}

bool crc13_check(unsigned char const *data, int length)
{
    return crc13(data, length) == 0;
}
