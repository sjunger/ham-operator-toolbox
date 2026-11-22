// Die 77-Bit-Nutzlast von FT8/FT4: auspacken und packen
// (Port von ftx/message.py). Reihenfolgen, Prüfungen und Texte folgen dem
// Original genau -- die Python-Tests sind der Maßstab.

#include "ftx/message.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <regex>
#include <sstream>

namespace ftx {

namespace {

using u128 = unsigned __int128;

// --- Zeichentabellen ---------------------------------------------------------

const std::string T_FULL = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ+-./?";
const std::string T_CALL58 = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ/";
const std::string T_A = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";  // 37: Präfixzeichen
const std::string T_B = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";   // 36
const std::string T_C = "0123456789";                             // 10: Rufgebiet
const std::string T_D = " ABCDEFGHIJKLMNOPQRSTUVWXYZ";            // 27: Suffix

//! Ab hier trägt das 15-Bit-Feld einen Rapport statt eines Locators.
constexpr int MAXGRID4 = 32400;
constexpr int64_t NTOKENS = 2063592;
constexpr int64_t MAX22 = 4194304;
//! Multiplikator der Rufzeichen-Streuwertfunktion (WSJT-X ihashcall).
constexpr uint64_t HASH_MULT = 47055833459ULL;

const std::vector<std::string> ARRL_SECTIONS = {
    "AB", "AK", "AL", "AR", "AZ", "BC", "CO", "CT", "DE", "EB",
    "EMA", "ENY", "EPA", "EWA", "GA", "GH", "IA", "ID", "IL", "IN",
    "KS", "KY", "LA", "LAX", "NS", "MB", "MDC", "ME", "MI", "MN",
    "MO", "MS", "MT", "NC", "ND", "NE", "NFL", "NH", "NL", "NLI",
    "NM", "NNJ", "NNY", "TER", "NTX", "NV", "OH", "OK", "ONE", "ONN",
    "ONS", "OR", "ORG", "PAC", "PR", "QC", "RI", "SB", "SC", "SCV",
    "SD", "SDG", "SF", "SFL", "SJV", "SK", "SNJ", "STX", "SV", "TN",
    "UT", "VA", "VI", "VT", "WCF", "WI", "WMA", "WNY", "WPA", "WTX",
    "WV", "WWA", "WY", "DX", "PE", "NB",
};

std::vector<std::string> make_rtty_multipliers() {
    std::vector<std::string> out = {
        "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
        "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
        "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
        "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC",
        "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
        "NB", "NS", "QC", "ON", "MB", "SK", "AB", "BC", "NWT", "NF",
        "LB", "NU", "YT", "PEI", "DC", "DR", "FR", "GD", "GR", "OV",
        "ZH", "ZL",
    };
    char buf[8];
    for (int i = 1; i < 100; ++i) {
        std::snprintf(buf, sizeof buf, "X%02d", i);
        out.emplace_back(buf);
    }
    return out;
}

const std::vector<std::string> RTTY_MULTIPLIERS = make_rtty_multipliers();

// --- Zeichenketten-Hilfen im Stil von Python ----------------------------------

bool is_digit(char c) { return c >= '0' && c <= '9'; }
bool is_alpha(char c) { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'); }
bool is_alnum(char c) { return is_digit(c) || is_alpha(c); }

bool all_digits(const std::string& s) {
    return !s.empty() && std::all_of(s.begin(), s.end(), is_digit);
}
bool all_alpha(const std::string& s) {
    return !s.empty() && std::all_of(s.begin(), s.end(), is_alpha);
}

std::string strip(const std::string& s, const char* chars = " \t\r\n") {
    const size_t a = s.find_first_not_of(chars);
    if (a == std::string::npos) return "";
    const size_t b = s.find_last_not_of(chars);
    return s.substr(a, b - a + 1);
}

bool starts_with(const std::string& s, const std::string& p) {
    return s.size() >= p.size() && s.compare(0, p.size(), p) == 0;
}
bool ends_with(const std::string& s, const std::string& p) {
    return s.size() >= p.size() && s.compare(s.size() - p.size(), p.size(), p) == 0;
}

//! Python-Slice s[1:-1].
std::string inner(const std::string& s) {
    return s.size() >= 2 ? s.substr(1, s.size() - 2) : std::string();
}

std::vector<std::string> split_ws(const std::string& s) {
    std::vector<std::string> out;
    std::istringstream in(s);
    std::string w;
    while (in >> w) out.push_back(w);
    return out;
}

std::string join(const std::vector<std::string>& parts, const std::string& sep = " ") {
    std::string out;
    for (size_t i = 0; i < parts.size(); ++i) {
        if (i) out += sep;
        out += parts[i];
    }
    return out;
}

//! " ".join(p for p in parts if p)
std::string join_nonempty(std::initializer_list<std::string> parts) {
    std::vector<std::string> keep;
    for (const auto& p : parts) {
        if (!p.empty()) keep.push_back(p);
    }
    return join(keep);
}

std::string rjust(const std::string& s, size_t width) {
    return s.size() >= width ? s : std::string(width - s.size(), ' ') + s;
}
std::string ljust(const std::string& s, size_t width) {
    return s.size() >= width ? s : s + std::string(width - s.size(), ' ');
}

std::string to_upper(std::string s) {
    for (char& c : s) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    return s;
}

int index_of(const std::string& table, char c) {
    const size_t i = table.find(c);
    return i == std::string::npos ? -1 : static_cast<int>(i);
}

//! Signalrapport mit Vorzeichen, immer zweistellig: "-09", "+13".
std::string report(int value) {
    char buf[16];
    std::snprintf(buf, sizeof buf, "%+03d", value);
    return buf;
}

int list_index(const std::vector<std::string>& list, const std::string& v) {
    auto it = std::find(list.begin(), list.end(), v);
    return it == list.end() ? -1 : static_cast<int>(it - list.begin());
}

}  // namespace

// --- Bit-Hilfen ----------------------------------------------------------------

u128 get_bits(const Bits77& bits, int start, int n) {
    u128 value = 0;
    for (int i = start; i < start + n; ++i) value = (value << 1) | bits[i];
    return value;
}

void put_bits(Bits77& bits, int start, int n, u128 value) {
    if (value >= (static_cast<u128>(1) << n)) {
        throw PackError("Wert passt nicht in " + std::to_string(n) + " Bit");
    }
    for (int i = 0; i < n; ++i) bits[start + i] = static_cast<uint8_t>((value >> (n - 1 - i)) & 1);
}

// --- Rufzeichen-Hashes -----------------------------------------------------------

uint32_t callsign_hash(const std::string& callsign, int width) {
    uint64_t n58 = 0;
    const std::string padded = (callsign + "           ").substr(0, 11);
    for (char ch : padded) {
        const int j = index_of(T_CALL58, ch);
        if (j < 0) throw PackError(std::string("Zeichen '") + ch + "' ist in Rufzeichen nicht erlaubt");
        n58 = 38 * n58 + static_cast<uint64_t>(j);
    }
    return static_cast<uint32_t>((HASH_MULT * n58) >> (64 - width));
}

namespace {
int width_slot(int width) { return width == 10 ? 0 : (width == 12 ? 1 : 2); }
}  // namespace

void CallsignHashes::add(const std::string& raw) {
    const std::string callsign = strip(strip(raw), "<>");
    if (callsign.size() < 3) return;
    uint32_t h[3];
    try {
        h[0] = callsign_hash(callsign, 10);
        h[1] = callsign_hash(callsign, 12);
        h[2] = callsign_hash(callsign, 22);
    } catch (const PackError&) {
        return;  // enthält Zeichen außerhalb des Rufzeichenalphabets
    }
    for (int k = 0; k < 3; ++k) tables_[k][h[k]] = callsign;
    ++tick_;
    auto it = heard_index_.find(callsign);
    if (it == heard_index_.end()) {
        heard_index_[callsign] = heard_.size();
        heard_.emplace_back(callsign, tick_);
    } else {
        heard_[it->second].second = tick_;
    }
}

void CallsignHashes::note_frequency(const std::string& raw, double freq_hz) {
    const std::string callsign = strip(strip(raw), "<>");
    if (callsign.size() < 3) return;
    auto it = where_index_.find(callsign);
    if (it == where_index_.end()) {
        where_index_[callsign] = where_.size();
        where_.emplace_back(callsign, freq_hz);
    } else {
        where_[it->second].second = freq_hz;
    }
}

long CallsignHashes::heard_tick(const std::string& call) const {
    auto it = heard_index_.find(call);
    return it == heard_index_.end() ? 0 : heard_[it->second].second;
}

std::vector<std::string> CallsignHashes::near(double freq_hz, double window_hz, int limit) const {
    std::vector<std::pair<std::string, long>> hits;
    for (const auto& [call, f] : where_) {
        if (std::abs(f - freq_hz) <= window_hz) hits.emplace_back(call, heard_tick(call));
    }
    std::stable_sort(hits.begin(), hits.end(),
                     [](const auto& a, const auto& b) { return a.second > b.second; });
    std::vector<std::string> out;
    for (size_t i = 0; i < hits.size() && static_cast<int>(i) < std::max(0, limit); ++i) {
        out.push_back(hits[i].first);
    }
    return out;
}

std::vector<std::string> CallsignHashes::recent(int limit) const {
    auto order = heard_;
    std::stable_sort(order.begin(), order.end(),
                     [](const auto& a, const auto& b) { return a.second > b.second; });
    std::vector<std::string> out;
    for (size_t i = 0; i < order.size() && static_cast<int>(i) < std::max(0, limit); ++i) {
        out.push_back(order[i].first);
    }
    return out;
}

std::string CallsignHashes::lookup(uint32_t value, int width) const {
    const auto& table = tables_[width_slot(width)];
    auto it = table.find(value);
    return (it != table.end() && !it->second.empty()) ? "<" + it->second + ">" : "<...>";
}

// --- Teilfelder --------------------------------------------------------------------

bool callsign_is_valid(const std::string& raw) {
    const std::string call = strip(raw);
    if (call.size() < 3 || call[0] == 'Q') return false;
    int i0 = -1;
    for (size_t i = 0; i < call.size(); ++i) {
        if (is_digit(call[i])) i0 = static_cast<int>(i);
    }
    if (i0 < 0) return false;
    if (i0 != 1 && i0 != 2) return false;
    const std::string prefix = call.substr(0, i0);
    const std::string suffix = call.substr(i0 + 1);
    if (!std::any_of(prefix.begin(), prefix.end(), is_alpha)) return false;
    return std::all_of(suffix.begin(), suffix.end(), is_alpha);
}

namespace {

std::string unpack28(int64_t n28, const CallsignHashes& hashes) {
    if (n28 < NTOKENS) {
        if (n28 == 0) return "DE";
        if (n28 == 1) return "QRZ";
        if (n28 == 2) return "CQ";
        if (n28 <= 1002) {
            char buf[16];
            std::snprintf(buf, sizeof buf, "CQ %03d", static_cast<int>(n28 - 3));
            return buf;
        }
        if (n28 <= 532443) {
            int64_t n = n28 - 1003;
            std::string chars;
            for (int i = 0; i < 4; ++i) {
                chars += T_D[n % 27];
                n /= 27;
            }
            std::reverse(chars.begin(), chars.end());
            return strip("CQ " + strip(chars));
        }
        throw UnpackError("28-Bit-Token ist nicht vergeben");
    }
    n28 -= NTOKENS;
    if (n28 < MAX22) return hashes.lookup(static_cast<uint32_t>(n28), 22);

    const int64_t n = n28 - MAX22;
    std::string call;
    call += T_A[(n / (36LL * 10 * 27 * 27 * 27)) % 37];
    call += T_B[(n / (10LL * 27 * 27 * 27)) % 36];
    call += T_C[(n / (27LL * 27 * 27)) % 10];
    call += T_D[(n / (27LL * 27)) % 27];
    call += T_D[(n / 27) % 27];
    call += T_D[n % 27];
    call = strip(call);
    if (call.find(' ') != std::string::npos || !callsign_is_valid(call)) {
        throw UnpackError("ungültiges Rufzeichen '" + call + "'");
    }
    return call;
}

//! Richtet ein Rufzeichen im sechsstelligen Raster aus (Rufgebiet auf
//! Position 2). Maßgeblich ist die *letzte* Ziffer (S51NOP).
bool align_basecall(const std::string& in, std::string& out) {
    int area = -1;
    for (size_t i = 0; i < in.size(); ++i) {
        if (is_digit(in[i])) area = static_cast<int>(i);
    }
    if (area < 0) return false;
    std::string call = in;
    if (area == 1) {
        call = " " + call;
    } else if (area != 2) {
        return false;
    }
    if (call.size() > 6) return false;
    out = ljust(call, 6);
    return true;
}

//! Wert eines ausgerichteten Rufzeichens; false, wenn ein Zeichen nicht passt.
bool aligned_value(const std::string& call, int64_t& n) {
    int a = index_of(T_A, call[0]), b = index_of(T_B, call[1]), c = index_of(T_C, call[2]);
    if (a < 0 || b < 0 || c < 0) return false;
    n = (static_cast<int64_t>(a) * 36 + b) * 10 + c;
    for (int i = 3; i < 6; ++i) {
        const int d = index_of(T_D, call[i]);
        if (d < 0) return false;
        n = n * 27 + d;
    }
    return true;
}

std::string special_prefix(const std::string& call) {
    if (starts_with(call, "3DA0") && call.size() > 4) return "3D0" + call.substr(4);
    if (starts_with(call, "3X") && call.size() > 2 && is_alpha(call[2])) return "Q" + call.substr(2);
    return call;
}

}  // namespace

int64_t pack28(const std::string& raw, CallsignHashes* /*hashes*/) {
    const std::string text = strip(raw);
    if (text == "DE") return 0;
    if (text == "QRZ") return 1;
    if (text == "CQ") return 2;
    if (starts_with(text, "CQ ")) {
        const std::string arg = strip(text.substr(3));
        if (all_digits(arg) && arg.size() == 3) return 3 + std::stoi(arg);
        if (arg.size() >= 1 && arg.size() <= 4 &&
            std::all_of(arg.begin(), arg.end(), [](char c) { return index_of(T_D, c) >= 0; })) {
            int64_t n = 0;
            for (char ch : rjust(arg, 4)) n = 27 * n + index_of(T_D, ch);
            return 1003 + n;
        }
        throw PackError("CQ-Zusatz '" + arg + "' nicht darstellbar");
    }
    if (starts_with(text, "<") && ends_with(text, ">")) {
        return NTOKENS + callsign_hash(inner(text), 22);
    }
    const std::string call = special_prefix(text);
    if (call.size() > 6) return NTOKENS + callsign_hash(text, 22);
    std::string aligned;
    if (!align_basecall(call, aligned)) return NTOKENS + callsign_hash(text, 22);
    int64_t n = 0;
    if (!aligned_value(aligned, n)) return NTOKENS + callsign_hash(text, 22);
    return n + NTOKENS + MAX22;
}

namespace {

std::string unpack_grid4(int64_t n) {
    if (n < 0 || n >= 18 * 18 * 10 * 10) throw UnpackError("Locatorwert außerhalb des Bereichs");
    const int j1 = static_cast<int>(n / 1800);
    n %= 1800;
    const int j2 = static_cast<int>(n / 100);
    n %= 100;
    std::string g;
    g += static_cast<char>('A' + j1);
    g += static_cast<char>('A' + j2);
    g += static_cast<char>('0' + n / 10);
    g += static_cast<char>('0' + n % 10);
    return g;
}

std::string unpack_grid6(int64_t n) {
    if (n < 0 || n >= 18LL * 18 * 10 * 10 * 24 * 24) throw UnpackError("Locatorwert außerhalb des Bereichs");
    const int64_t j1 = n / (18LL * 10 * 10 * 24 * 24);
    n %= 18LL * 10 * 10 * 24 * 24;
    const int64_t j2 = n / (10LL * 10 * 24 * 24);
    n %= 10LL * 10 * 24 * 24;
    const int64_t j3 = n / (10LL * 24 * 24);
    n %= 10LL * 24 * 24;
    const int64_t j4 = n / (24 * 24);
    n %= 24 * 24;
    const int64_t j5 = n / 24, j6 = n % 24;
    std::string g;
    g += static_cast<char>('A' + j1);
    g += static_cast<char>('A' + j2);
    g += static_cast<char>('0' + j3);
    g += static_cast<char>('0' + j4);
    g += static_cast<char>('A' + j5);
    g += static_cast<char>('A' + j6);
    return g;
}

std::string unpack_grid_wspr(int64_t n) {
    if (n < 0 || n >= 18LL * 18 * 10 * 10 * 25 * 25) throw UnpackError("Locatorwert außerhalb des Bereichs");
    const int64_t j1 = n / (18LL * 10 * 10 * 25 * 25);
    n %= 18LL * 10 * 10 * 25 * 25;
    const int64_t j2 = n / (10LL * 10 * 25 * 25);
    n %= 10LL * 10 * 25 * 25;
    const int64_t j3 = n / (10LL * 25 * 25);
    n %= 10LL * 25 * 25;
    const int64_t j4 = n / (25 * 25);
    n %= 25 * 25;
    const int64_t j5 = n / 25, j6 = n % 25;
    std::string g;
    g += static_cast<char>('A' + j1);
    g += static_cast<char>('A' + j2);
    g += static_cast<char>('0' + j3);
    g += static_cast<char>('0' + j4);
    if (!(j5 == 24 && j6 == 24)) {
        g += static_cast<char>('A' + j5);
        g += static_cast<char>('A' + j6);
    }
    return g;
}

bool is_grid4(const std::string& g) {
    return g.size() == 4 && g[0] >= 'A' && g[0] <= 'R' && g[1] >= 'A' && g[1] <= 'R' &&
           is_digit(g[2]) && is_digit(g[3]);
}

int pack_grid4(const std::string& grid) {
    const std::string g = to_upper(grid);
    if (!is_grid4(g)) throw PackError("'" + grid + "' ist kein 4-stelliger Locator");
    return (((g[0] - 'A') * 18 + (g[1] - 'A')) * 10 + (g[2] - '0')) * 10 + (g[3] - '0');
}

int pack_grid6(const std::string& grid) {
    const std::string g = to_upper(grid);
    if (!(g.size() == 6 && is_grid4(g.substr(0, 4)) && g[4] >= 'A' && g[4] <= 'X' &&
          g[5] >= 'A' && g[5] <= 'X')) {
        throw PackError("'" + grid + "' ist kein 6-stelliger Locator");
    }
    int n = (g[0] - 'A') * 18 + (g[1] - 'A');
    n = (n * 10 + (g[2] - '0')) * 10 + (g[3] - '0');
    return (n * 24 + (g[4] - 'A')) * 24 + (g[5] - 'A');
}

}  // namespace

std::pair<double, double> locator_to_latlon(const std::string& locator) {
    const std::string v = to_upper(strip(locator));
    const bool ok4 = v.size() >= 4 && is_grid4(v.substr(0, 4));
    const bool ok = ok4 && (v.size() == 4 || (v.size() == 6 && v[4] >= 'A' && v[4] <= 'X' &&
                                              v[5] >= 'A' && v[5] <= 'X'));
    if (!ok) throw std::invalid_argument("'" + locator + "' ist kein gültiger Locator");
    double lon = -180.0 + (v[0] - 'A') * 20.0 + (v[2] - '0') * 2.0;
    double lat = -90.0 + (v[1] - 'A') * 10.0 + (v[3] - '0') * 1.0;
    if (v.size() == 6) {
        lon += (v[4] - 'A') * (2.0 / 24.0);
        lat += (v[5] - 'A') * (1.0 / 24.0);
        lon += 1.0 / 24.0;
        lat += 0.5 / 24.0;
    } else {
        lon += 1.0;
        lat += 0.5;
    }
    return {lat, lon};
}

// --- Auspacken ------------------------------------------------------------------------

namespace {

Message make(std::string text, int i3, int n3, std::string kind,
             std::vector<std::string> calls = {}, std::string to = "", std::string de = "",
             std::string grid = "") {
    Message m;
    m.text = std::move(text);
    m.i3 = i3;
    m.n3 = n3;
    m.kind = std::move(kind);
    m.callsigns = std::move(calls);
    m.call_to = std::move(to);
    m.call_de = std::move(de);
    m.grid = std::move(grid);
    return m;
}

int64_t g64(const Bits77& b, int start, int n) { return static_cast<int64_t>(get_bits(b, start, n)); }

std::string unpack_free_text(const Bits77& bits) {
    u128 value = get_bits(bits, 0, 71);
    std::string chars;
    for (int i = 0; i < 13; ++i) {
        chars += T_FULL[static_cast<int>(value % 42)];
        value /= 42;
    }
    std::reverse(chars.begin(), chars.end());
    return strip(chars);
}

std::string unpack_telemetry(const Bits77& bits) {
    u128 value = get_bits(bits, 0, 71);
    static const char* hex = "0123456789ABCDEF";
    std::string s;
    while (value) {
        s += hex[static_cast<int>(value & 15)];
        value >>= 4;
    }
    std::reverse(s.begin(), s.end());
    return s.empty() ? "0" : s;
}

Message unpack_wspr(const Bits77& bits, const CallsignHashes& hashes) {
    const int j48 = static_cast<int>(g64(bits, 47, 1)), j49 = static_cast<int>(g64(bits, 48, 1)),
              j50 = static_cast<int>(g64(bits, 49, 1));
    int kind;
    if (j50 == 1) kind = 2;
    else if (j49 == 0) kind = 1;
    else if (j48 == 0) kind = 3;
    else throw UnpackError("WSPR-Untertyp nicht erkennbar");

    if (kind == 1) {
        const int64_t n28 = g64(bits, 0, 28), igrid4 = g64(bits, 28, 15), idbm = g64(bits, 43, 5);
        const long dbm = std::lround(idbm * 10.0 / 3.0);
        if (dbm < 0 || dbm > 60) throw UnpackError("WSPR-Leistungsangabe unplausibel");
        const std::string call = unpack28(n28, hashes);
        const std::string grid = unpack_grid4(igrid4);
        return make(call + " " + grid + " " + std::to_string(dbm), 0, 6, "WSPR");
    }
    if (kind == 3) {
        const int64_t n22 = g64(bits, 0, 22), igrid6 = g64(bits, 22, 25);
        const std::string call = unpack28(n22 + NTOKENS, hashes);
        return make(call + " " + unpack_grid_wspr(igrid6), 0, 6, "WSPR");
    }
    throw UnpackError("WSPR-Untertyp 2 wird nicht unterstützt");
}

Message unpack_type0(const Bits77& bits, int n3, CallsignHashes& hashes) {
    if (n3 == 0) {
        std::string text = unpack_free_text(bits);
        if (text.empty()) throw UnpackError("leerer Freitext");
        return make(text, 0, 0, "Freitext");
    }
    if (n3 == 1) {  // DXpedition: 28 28 10 5
        const int64_t n28a = g64(bits, 0, 28), n28b = g64(bits, 28, 28);
        const int64_t n10 = g64(bits, 56, 10), n5 = g64(bits, 66, 5);
        if (n28a <= 2 || n28b <= 2) throw UnpackError("DXpedition-Nachricht ohne Rufzeichen");
        const std::string call1 = unpack28(n28a, hashes);
        const std::string call2 = unpack28(n28b, hashes);
        const std::string call3 = hashes.lookup(static_cast<uint32_t>(n10), 10);
        const std::string text = call1 + " RR73; " + call2 + " " + call3 + " " +
                                 report(static_cast<int>(2 * n5 - 30));
        // Wer hier sendet, ist call3 -- die DXpedition selbst; call1 und
        // call2 sind beide angesprochen.
        return make(text, 0, 1, "DXpedition", {call1, call2}, call2, call3);
    }
    if (n3 == 3 || n3 == 4) {  // ARRL Field Day: 28 28 1 4 3 7
        const int64_t n28a = g64(bits, 0, 28), n28b = g64(bits, 28, 28);
        const int64_t ir = g64(bits, 56, 1), ntx = g64(bits, 57, 4);
        const int64_t nclass = g64(bits, 61, 3), isec = g64(bits, 64, 7);
        if (isec < 1 || isec > static_cast<int64_t>(ARRL_SECTIONS.size())) {
            throw UnpackError("ARRL-Sektion unbekannt");
        }
        if (n28a <= 2 || n28b <= 2) throw UnpackError("Field-Day-Nachricht ohne Rufzeichen");
        const std::string call1 = unpack28(n28a, hashes);
        const std::string call2 = unpack28(n28b, hashes);
        const int64_t count = ntx + 1 + (n3 == 4 ? 16 : 0);
        const std::string exch = std::to_string(count) + static_cast<char>('A' + nclass);
        const std::string text = call1 + " " + call2 + " " + (ir ? "R " : "") + exch + " " +
                                 ARRL_SECTIONS[isec - 1];
        return make(text, 0, n3, "ARRL Field Day", {call1, call2}, call1, call2);
    }
    if (n3 == 5) return make(unpack_telemetry(bits), 0, 5, "Telemetrie");
    if (n3 == 6) return unpack_wspr(bits, hashes);
    throw UnpackError("Untertyp 0." + std::to_string(n3) + " ist nicht vergeben");
}

Message unpack_standard(const Bits77& bits, int i3, CallsignHashes& hashes) {
    const int64_t n28a = g64(bits, 0, 28), ipa = g64(bits, 28, 1);
    const int64_t n28b = g64(bits, 29, 28), ipb = g64(bits, 57, 1);
    const int64_t ir = g64(bits, 58, 1), igrid4 = g64(bits, 59, 15);

    std::string call1 = unpack28(n28a, hashes);
    std::string call2 = unpack28(n28b, hashes);
    const std::string suffix = i3 == 1 ? "/R" : "/P";
    std::vector<std::string> heard;
    if (!starts_with(call1, "<") && !starts_with(call1, "CQ") && call1 != "DE" && call1 != "QRZ") {
        if (ipa) call1 += suffix;
        heard.push_back(call1);
    }
    if (!starts_with(call2, "<")) {
        if (ipb) call2 += suffix;
        heard.push_back(call2);
    }

    std::string extra;
    if (igrid4 <= MAXGRID4) {
        const std::string grid = unpack_grid4(igrid4);
        if (ir && starts_with(call1, "CQ")) throw UnpackError("CQ mit gesetztem R-Bit ist nicht zulässig");
        extra = (ir ? "R " : "") + grid;
    } else {
        const int64_t irpt = igrid4 - MAXGRID4;
        if (irpt >= 2 && starts_with(call1, "CQ")) throw UnpackError("CQ mit Rapport ist nicht zulässig");
        if (irpt == 1) extra = "";
        else if (irpt == 2) extra = "RRR";
        else if (irpt == 3) extra = "RR73";
        else if (irpt == 4) extra = "73";
        else {
            int64_t snr = irpt - 35;
            if (snr > 50) snr -= 101;
            extra = (ir ? "R" : "") + report(static_cast<int>(snr));
        }
    }

    const std::string text = join_nonempty({call1, call2, extra});
    for (const auto& call : heard) hashes.add(call);
    // RR73 ist eine Bestätigung, aber zugleich ein gültiges Quadrat -- es darf
    // nicht als Standort weitergereicht werden (sonst Ostsibirien).
    std::string grid = igrid4 <= MAXGRID4 ? extra.substr(extra.size() >= 4 ? extra.size() - 4 : 0) : "";
    if (grid == "RR73") grid.clear();
    return make(text, i3, 0, "Standard", heard, call1, call2, grid);
}

Message unpack_rtty(const Bits77& bits, CallsignHashes& hashes) {
    const int64_t itu = g64(bits, 0, 1);
    const int64_t n28a = g64(bits, 1, 28), n28b = g64(bits, 29, 28);
    const int64_t ir = g64(bits, 57, 1), irpt = g64(bits, 58, 3), nexch = g64(bits, 61, 13);

    const std::string call1 = unpack28(n28a, hashes);
    const std::string call2 = unpack28(n28b, hashes);
    const std::string rst = "5" + std::to_string(irpt + 2) + "9";

    std::string exch;
    if (nexch > 8000) {
        const int64_t imult = nexch - 8000;
        if (imult < 1 || imult > static_cast<int64_t>(RTTY_MULTIPLIERS.size())) {
            throw UnpackError("RTTY-Multiplikator unbekannt");
        }
        exch = RTTY_MULTIPLIERS[imult - 1];
    } else if (nexch >= 1 && nexch <= 7999) {
        char buf[16];
        std::snprintf(buf, sizeof buf, "%04d", static_cast<int>(nexch));
        exch = buf;
    } else {
        throw UnpackError("RTTY-Austausch unplausibel");
    }

    std::vector<std::string> parts;
    if (itu) parts.push_back("TU;");
    parts.push_back(call1);
    parts.push_back(call2);
    if (ir) parts.push_back("R");
    parts.push_back(rst);
    parts.push_back(exch);
    std::vector<std::string> heard;
    for (const auto& c : {call1, call2}) {
        if (!starts_with(c, "<") && !starts_with(c, "CQ")) heard.push_back(c);
    }
    for (const auto& call : heard) hashes.add(call);
    return make(join(parts), 3, 0, "ARRL RTTY Roundup", heard, call1, call2);
}

Message unpack_nonstandard(const Bits77& bits, CallsignHashes& hashes) {
    const uint32_t n12 = static_cast<uint32_t>(g64(bits, 0, 12));
    uint64_t value = static_cast<uint64_t>(get_bits(bits, 12, 58));
    const int64_t iflip = g64(bits, 70, 1), nrpt = g64(bits, 71, 2), icq = g64(bits, 73, 1);

    std::string chars;
    for (int i = 0; i < 11; ++i) {
        chars += T_CALL58[value % 38];
        value /= 38;
    }
    std::reverse(chars.begin(), chars.end());
    const std::string call_long = strip(chars);
    if (!nonstandard_call_is_plausible(call_long)) {
        throw UnpackError("'" + call_long + "' ist kein Rufzeichen");
    }
    const std::string hashed = hashes.lookup(n12, 12);
    const std::string call1 = iflip ? call_long : hashed;
    const std::string call2 = iflip ? hashed : call_long;

    std::string text;
    if (icq) {
        text = "CQ " + call_long;
    } else {
        static const char* extras[] = {"", "RRR", "RR73", "73"};
        text = join_nonempty({call1, call2, extras[nrpt]});
    }
    std::vector<std::string> heard;
    if (call_long.size() >= 3) {
        hashes.add(call_long);
        heard.push_back(call_long);
    }
    return make(text, 4, 0, "Nicht-Standard-Rufzeichen", heard, icq ? "CQ" : call1,
                icq ? call_long : call2);
}

Message unpack_eu_vhf(const Bits77& bits, const CallsignHashes& hashes) {
    const uint32_t n12 = static_cast<uint32_t>(g64(bits, 0, 12));
    const uint32_t n22 = static_cast<uint32_t>(g64(bits, 12, 22));
    const int64_t ir = g64(bits, 34, 1), irpt = g64(bits, 35, 3);
    const int64_t iserial = g64(bits, 38, 11), igrid6 = g64(bits, 49, 25);

    const std::string call1 = hashes.lookup(n12, 12);
    const std::string call2 = hashes.lookup(n22, 22);
    char exch[16];
    std::snprintf(exch, sizeof exch, "%2d%04d", static_cast<int>(52 + irpt), static_cast<int>(iserial));
    const std::string grid = unpack_grid6(igrid6);
    std::vector<std::string> parts = {call1, call2};
    if (ir) parts.push_back("R");
    parts.push_back(exch);
    parts.push_back(grid);
    return make(join(parts), 5, 0, "EU-VHF-Contest");
}

}  // namespace

bool nonstandard_call_is_plausible(const std::string& raw) {
    const std::string call = strip(raw);
    if (call.size() < 3 || call.size() > 11) return false;
    if (call[0] == '0' || call[0] == '1') return false;  // kein ITU-Präfix beginnt so
    std::vector<std::string> parts;
    size_t pos = 0;
    while (true) {
        const size_t slash = call.find('/', pos);
        parts.push_back(call.substr(pos, slash == std::string::npos ? std::string::npos : slash - pos));
        if (slash == std::string::npos) break;
        pos = slash + 1;
    }
    if (parts.size() > 2) return false;
    for (const auto& p : parts) {
        if (p.empty()) return false;
    }
    if (!std::any_of(call.begin(), call.end(), is_digit) || !std::any_of(call.begin(), call.end(), is_alpha)) {
        return false;
    }
    for (const auto& part : parts) {
        if (!std::all_of(part.begin(), part.end(), is_alnum)) return false;
        int groups = 0;
        bool previous = false;
        for (char ch : part) {
            if (is_digit(ch) && !previous) ++groups;
            previous = is_digit(ch);
        }
        if (groups > 1) return false;
    }
    return true;
}

Message unpack(const Bits77& bits, CallsignHashes& hashes) {
    const int n3 = static_cast<int>(get_bits(bits, 71, 3));
    const int i3 = static_cast<int>(get_bits(bits, 74, 3));
    if (i3 == 0) return unpack_type0(bits, n3, hashes);
    if (i3 == 1 || i3 == 2) return unpack_standard(bits, i3, hashes);
    if (i3 == 3) return unpack_rtty(bits, hashes);
    if (i3 == 4) return unpack_nonstandard(bits, hashes);
    if (i3 == 5) return unpack_eu_vhf(bits, hashes);
    throw UnpackError("Nachrichtentyp i3=" + std::to_string(i3) + " ist nicht vergeben");
}

// --- Packen ------------------------------------------------------------------------------

namespace {

//! [A-Z0-9]{1,2}[0-9][A-Z]{0,3} als Ganzes.
bool is_std_call(const std::string& c) {
    static const std::regex re("[A-Z0-9]{1,2}[0-9][A-Z]{0,3}");
    return std::regex_match(c, re);
}

bool basecall_value(const std::string& raw, int64_t& n) {
    const std::string call = special_prefix(raw);
    if (call.size() > 6 || !is_std_call(call)) return false;
    std::string aligned;
    if (!align_basecall(call, aligned)) return false;
    return aligned_value(aligned, n);
}

//! Zerlegt in Felder und fasst dabei "CQ" mit seinem Zusatz zusammen.
std::vector<std::string> split_fields(const std::string& text) {
    std::vector<std::string> words = split_ws(text);
    if (words.size() >= 2 && words[0] == "CQ") {
        const std::string& w = words[1];
        if ((w.size() == 3 && all_digits(w)) || (w.size() >= 1 && w.size() <= 4 && all_alpha(w))) {
            std::vector<std::string> merged = {"CQ " + w};
            merged.insert(merged.end(), words.begin() + 2, words.end());
            words = merged;
        }
    }
    return words;
}

//! [+-]?[0-9]{1,2} als Ganzes.
bool is_report(const std::string& s) {
    size_t i = (!s.empty() && (s[0] == '+' || s[0] == '-')) ? 1 : 0;
    const size_t digits = s.size() - i;
    if (digits < 1 || digits > 2) return false;
    for (; i < s.size(); ++i) {
        if (!is_digit(s[i])) return false;
    }
    return true;
}

//! Das 15-Bit-Feld plus R-Bit aus Locator, Rapport oder Kürzel.
std::pair<int, int> pack_extra(std::string extra) {
    if (extra.empty()) return {0, MAXGRID4 + 1};
    if (extra == "RRR") return {0, MAXGRID4 + 2};
    if (extra == "RR73") return {0, MAXGRID4 + 3};
    if (extra == "73") return {0, MAXGRID4 + 4};
    int ir = 0;
    if (starts_with(extra, "R ") || starts_with(extra, "R-") || starts_with(extra, "R+")) {
        ir = 1;
        extra = extra.substr(1);
        extra.erase(0, extra.find_first_not_of(" \t\r\n") == std::string::npos
                           ? extra.size()
                           : extra.find_first_not_of(" \t\r\n"));
    }
    if (is_grid4(extra)) return {ir, pack_grid4(extra)};
    if (is_report(extra)) {
        const int snr = std::stoi(extra);
        if (snr < -50 || snr > 49) throw PackError("Rapport außerhalb -50..+49");
        const int irpt = (snr >= -50 && snr <= -31) ? snr + 101 : snr;
        return {ir, MAXGRID4 + irpt + 35};
    }
    throw PackError("Zusatzfeld '" + extra + "' nicht darstellbar");
}

Bits77 pack_standard(const std::string& text, CallsignHashes* hashes) {
    const auto fields = split_fields(text);
    if (fields.size() < 2 || fields.size() > 4) throw PackError("Standardnachricht braucht 2 bis 4 Felder");
    const std::string call_to = fields[0], call_de = fields[1];
    const std::string extra = join(std::vector<std::string>(fields.begin() + 2, fields.end()));

    int i3 = 1;
    bool has_r = false, has_p = false;
    std::vector<std::pair<std::string, int>> calls;
    for (std::string call : {call_to, call_de}) {
        int flag = 0;
        if (ends_with(call, "/R")) {
            has_r = true;
            call = call.substr(0, call.size() - 2);
            flag = 1;
        } else if (ends_with(call, "/P")) {
            has_p = true;
            call = call.substr(0, call.size() - 2);
            flag = 1;
        }
        calls.emplace_back(call, flag);
    }
    if (has_r && has_p) throw PackError("/R und /P lassen sich nicht mischen");
    if (has_p) i3 = 2;

    std::vector<std::pair<int64_t, int>> packed;
    for (const auto& [call, flag] : calls) {
        if (starts_with(call, "<") && ends_with(call, ">")) {
            packed.emplace_back(NTOKENS + callsign_hash(inner(call), 22), flag);
            continue;
        }
        if (call == "DE" || call == "QRZ" || call == "CQ" || starts_with(call, "CQ ")) {
            if (flag) throw PackError("Token kann keinen Zusatz tragen");
            packed.emplace_back(pack28(call, hashes), 0);
            continue;
        }
        int64_t value = 0;
        if (!basecall_value(call, value)) throw PackError("'" + call + "' ist kein Standardrufzeichen");
        packed.emplace_back(value + NTOKENS + MAX22, flag);
    }

    const auto [ir, igrid4] = pack_extra(extra);
    if (igrid4 > MAXGRID4 && igrid4 - MAXGRID4 >= 2 && starts_with(call_to, "CQ")) {
        throw PackError("CQ verträgt keinen Rapport");
    }
    Bits77 bits{};
    put_bits(bits, 0, 28, static_cast<u128>(packed[0].first));
    put_bits(bits, 28, 1, static_cast<u128>(packed[0].second));
    put_bits(bits, 29, 28, static_cast<u128>(packed[1].first));
    put_bits(bits, 57, 1, static_cast<u128>(packed[1].second));
    put_bits(bits, 58, 1, static_cast<u128>(ir));
    put_bits(bits, 59, 15, static_cast<u128>(igrid4));
    put_bits(bits, 74, 3, static_cast<u128>(i3));
    return bits;
}

Bits77 pack_nonstandard(const std::string& text, CallsignHashes* hashes) {
    const auto fields = split_fields(text);
    std::string call_to, call_de, extra;
    int icq = 0;
    if (fields.size() == 2 && fields[0] == "CQ") {
        call_to = "CQ";
        call_de = fields[1];
        icq = 1;
    } else if (fields.size() == 2 || fields.size() == 3) {
        call_to = fields[0];
        call_de = fields[1];
        extra = fields.size() == 3 ? fields[2] : "";
    } else {
        throw PackError("Nicht-Standard-Nachricht braucht 2 oder 3 Felder");
    }

    int nrpt;
    if (extra.empty()) nrpt = 0;
    else if (extra == "RRR") nrpt = 1;
    else if (extra == "RR73") nrpt = 2;
    else if (extra == "73") nrpt = 3;
    else throw PackError("Zusatz '" + extra + "' ist bei Typ 4 nicht erlaubt");

    // Genau eines der beiden Rufzeichen wird lang übertragen, das andere als
    // 12-Bit-Streuwert. Das lange ist das ohne spitze Klammern.
    const bool to_hashed = starts_with(call_to, "<");
    const bool de_hashed = starts_with(call_de, "<");
    std::string long_call, hashed_call;
    int iflip;
    if (icq) {
        long_call = call_de;
        iflip = 1;
    } else if (to_hashed && !de_hashed) {
        long_call = call_de;
        hashed_call = inner(call_to);
        iflip = 0;
    } else if (de_hashed && !to_hashed) {
        long_call = call_to;
        hashed_call = inner(call_de);
        iflip = 1;
    } else {
        throw PackError("Typ 4 braucht genau ein Rufzeichen in <>");
    }
    if (long_call.size() > 11 ||
        std::any_of(long_call.begin(), long_call.end(), [](char c) { return index_of(T_CALL58, c) < 0; })) {
        throw PackError("'" + long_call + "' passt nicht in 58 Bit");
    }
    uint64_t n58 = 0;
    for (char ch : rjust(long_call, 11)) n58 = 38 * n58 + static_cast<uint64_t>(index_of(T_CALL58, ch));
    const uint32_t n12 = hashed_call.empty() ? 0 : callsign_hash(hashed_call, 12);

    Bits77 bits{};
    put_bits(bits, 0, 12, n12);
    put_bits(bits, 12, 58, n58);
    put_bits(bits, 70, 1, static_cast<u128>(iflip));
    put_bits(bits, 71, 2, static_cast<u128>(nrpt));
    put_bits(bits, 73, 1, static_cast<u128>(icq));
    put_bits(bits, 74, 3, 4);
    if (hashes) hashes->add(long_call);
    return bits;
}

Bits77 pack_dxpedition(const std::string& text, CallsignHashes* hashes) {
    static const std::regex re(R"((\S+) RR73; (\S+) <([^>]+)> ([+-]\d+))");
    std::smatch m;
    if (!std::regex_match(text, m, re)) throw PackError("keine DXpedition-Nachricht");
    const int rpt = std::stoi(m[4].str());
    if (rpt % 2 || rpt < -30 || rpt > 32) {
        throw PackError("DXpedition-Rapport muss gerade sein und zwischen -30 und +32 liegen");
    }
    const int64_t n28a = pack28(m[1].str(), hashes), n28b = pack28(m[2].str(), hashes);
    if (n28a <= 2 || n28b <= 2) throw PackError("DXpedition-Nachricht braucht zwei Rufzeichen");
    Bits77 bits{};
    put_bits(bits, 0, 28, static_cast<u128>(n28a));
    put_bits(bits, 28, 28, static_cast<u128>(n28b));
    put_bits(bits, 56, 10, callsign_hash(m[3].str(), 10));
    put_bits(bits, 66, 5, static_cast<u128>((rpt + 30) / 2));
    put_bits(bits, 71, 3, 1);
    return bits;
}

Bits77 pack_field_day(const std::string& text, CallsignHashes* hashes) {
    static const std::regex re(R"((\S+) (\S+) (R )?(\d{1,2})([A-H]) ([A-Z]+))");
    std::smatch m;
    if (!std::regex_match(text, m, re)) throw PackError("keine Field-Day-Nachricht");
    const std::string section = m[6].str();
    const int isec = list_index(ARRL_SECTIONS, section);
    if (isec < 0) throw PackError("ARRL-Sektion unbekannt");
    const int count = std::stoi(m[4].str());
    if (count < 1 || count > 32) throw PackError("Field Day kennt 1 bis 32 Sender");
    const int n3 = count <= 16 ? 3 : 4;
    const int64_t n28a = pack28(m[1].str(), hashes), n28b = pack28(m[2].str(), hashes);
    if (n28a <= 2 || n28b <= 2) throw PackError("Field-Day-Nachricht braucht zwei Rufzeichen");
    Bits77 bits{};
    put_bits(bits, 0, 28, static_cast<u128>(n28a));
    put_bits(bits, 28, 28, static_cast<u128>(n28b));
    put_bits(bits, 56, 1, m[3].matched ? 1 : 0);
    put_bits(bits, 57, 4, static_cast<u128>(count - 1 - (n3 == 4 ? 16 : 0)));
    put_bits(bits, 61, 3, static_cast<u128>(m[5].str()[0] - 'A'));
    put_bits(bits, 64, 7, static_cast<u128>(isec + 1));
    put_bits(bits, 71, 3, static_cast<u128>(n3));
    return bits;
}

Bits77 pack_rtty(const std::string& text, CallsignHashes* hashes) {
    static const std::regex re(R"((TU; )?(\S+) (\S+) (R )?5([2-9])9 ([A-Z0-9]+))");
    std::smatch m;
    if (!std::regex_match(text, m, re)) throw PackError("keine RTTY-Roundup-Nachricht");
    const std::string exch = m[6].str();
    int nexch;
    if (all_digits(exch)) {
        nexch = std::stoi(exch);
        if (nexch < 1 || nexch > 7999) throw PackError("laufende Nummer 1 bis 7999");
    } else {
        const int i = list_index(RTTY_MULTIPLIERS, exch);
        if (i < 0) throw PackError("RTTY-Austausch ist weder Nummer noch Gebiet");
        nexch = 8000 + i + 1;
    }
    const int64_t n28a = pack28(m[2].str(), hashes), n28b = pack28(m[3].str(), hashes);
    Bits77 bits{};
    put_bits(bits, 0, 1, m[1].matched ? 1 : 0);
    put_bits(bits, 1, 28, static_cast<u128>(n28a));
    put_bits(bits, 29, 28, static_cast<u128>(n28b));
    put_bits(bits, 57, 1, m[4].matched ? 1 : 0);
    put_bits(bits, 58, 3, static_cast<u128>(std::stoi(m[5].str()) - 2));
    put_bits(bits, 61, 13, static_cast<u128>(nexch));
    put_bits(bits, 74, 3, 3);
    return bits;
}

Bits77 pack_eu_vhf(const std::string& text, CallsignHashes*) {
    static const std::regex re(R"(<([^>]+)> <([^>]+)> (R )?(5[2-9])(\d{4}) ([A-R][A-R]\d\d[A-X][A-X]))");
    std::smatch m;
    if (!std::regex_match(text, m, re)) throw PackError("keine EU-VHF-Contest-Nachricht");
    const int serial = std::stoi(m[5].str());
    if (serial >= (1 << 11)) throw PackError("laufende Nummer passt nicht in 11 Bit");
    Bits77 bits{};
    put_bits(bits, 0, 12, callsign_hash(m[1].str(), 12));
    put_bits(bits, 12, 22, callsign_hash(m[2].str(), 22));
    put_bits(bits, 34, 1, m[3].matched ? 1 : 0);
    put_bits(bits, 35, 3, static_cast<u128>(std::stoi(m[4].str()) - 52));
    put_bits(bits, 38, 11, static_cast<u128>(serial));
    put_bits(bits, 49, 25, static_cast<u128>(pack_grid6(m[6].str())));
    put_bits(bits, 74, 3, 5);
    return bits;
}

Bits77 pack_free_text(const std::string& text) {
    // Längeres abzuschneiden wäre der schlimmste Ausgang: gesendet würde eine
    // andere Nachricht als die, die der Bediener vor sich sieht.
    if (text.size() > 13) {
        throw PackError("'" + text + "' passt in keine Nachrichtenform und ist mit " +
                        std::to_string(text.size()) +
                        " Zeichen auch für Freitext zu lang (13 sind möglich)");
    }
    u128 value = 0;
    for (char ch : rjust(text, 13)) {
        const int idx = index_of(T_FULL, ch);
        if (idx < 0) throw PackError(std::string("Zeichen '") + ch + "' ist im Freitext nicht erlaubt");
        value = value * 42 + static_cast<u128>(idx);
    }
    Bits77 bits{};
    put_bits(bits, 0, 71, value);
    return bits;  // i3 = 0, n3 = 0
}

}  // namespace

Bits77 pack(const std::string& raw, CallsignHashes* hashes) {
    const std::string text = join(split_ws(to_upper(raw)));
    if (text.empty()) throw PackError("leerer Nachrichtentext");
    // Dieselbe Rangfolge wie WSJT-X: Standard, Nicht-Standard, Contest-Formen,
    // zuletzt Freitext.
    using Packer = Bits77 (*)(const std::string&, CallsignHashes*);
    for (Packer attempt : {pack_standard, pack_nonstandard, pack_dxpedition, pack_field_day,
                           pack_rtty, pack_eu_vhf}) {
        try {
            return attempt(text, hashes);
        } catch (const std::logic_error&) {
            continue;
        }
    }
    return pack_free_text(text);
}

}  // namespace ftx
