// Referenzwerkzeug (nur Prüfung): Original-Varicode von JS8Call baut Rahmen bzw. entpackt sie.
#include <QCoreApplication>
#include <QTextStream>
#include <iostream>
#include <string>
#include "varicode.h"
#include "decodedtext.h"
// Text maskieren: das JSC-Wörterbuch enthält u. a. Zeilenumbruch, Tabulator und Steuerzeichen.
static std::string m(QString const &t) {
  std::string o;
  for (QChar c : t) {
    ushort u = c.unicode();
    if (u == '\\') o += "\\\\";
    else if (u < 0x20 || u >= 0x7f) { char b[8]; snprintf(b, sizeof b, "\\u%04x", u); o += b; }
    else o += char(u);
  }
  return o;
}
int main(int argc, char **argv) {
  QCoreApplication app(argc, argv);
  std::string line;
  while (std::getline(std::cin, line)) {
    QStringList f = QString::fromStdString(line).split('\t');
    if (f.value(0) == "B" && f.size() >= 8) {
      Varicode::MessageInfo info;
      auto frames = Varicode::buildMessageFrames(f[1], f[2], f[3], f[7], f[4] == "1", f[5] == "1", f[6].toInt(), &info);
      QStringList out;
      for (auto &p : frames) out << p.first + ":" + QString::number(p.second);
      std::cout << out.join("|").toStdString() << "\t" << info.dirTo.toStdString() << "\t" << info.dirCmd.toStdString()
                << "\t" << info.dirNum.toStdString() << std::endl;
    } else if (f.value(0) == "D" && f.size() >= 4) {
      DecodedText d(f[1], f[2].toInt(), f[3].toInt());
      std::cout << int(d.frameType()) << "\t" << d.isHeartbeat() << "\t" << d.isAlt() << "\t"
                << m(d.compoundCall()) << "\t" << m(d.directedMessage().join("|")) << "\t"
                << m(d.extra()) << "\t" << m(d.message()) << std::endl;
    } else {
      std::cout << "?" << std::endl;
    }
  }
}
