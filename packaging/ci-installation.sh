#!/bin/bash
# Installiert oder deinstalliert TimberTalk ohne Rückfragen, so wie es eine Person von Hand täte.
# Nur für die CI (.github/workflows/installer.yml): ci-installation.sh installieren|deinstallieren

set -eu
# Git Bash hält unter Windows „/VERYSILENT“ sonst für einen Pfad und schreibt es um.
export MSYS2_ARG_CONV_EXCL="*" MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/../build/installer"

case "$(uname -s)-$1" in
Linux-installieren)
    sudo apt-get install -y --reinstall ./*.deb
    ;;
Linux-deinstallieren)
    sudo apt-get remove -y timbertalk
    ;;
Darwin-installieren)
    hdiutil attach -quiet -nobrowse -readonly ./*.dmg
    rm -rf /Applications/TimberTalk.app
    ditto /Volumes/TimberTalk/TimberTalk.app /Applications/TimberTalk.app
    cp "/Volumes/TimberTalk/TimberTalk deinstallieren.command" ../deinstallieren.command
    hdiutil detach -quiet /Volumes/TimberTalk
    ;;
Darwin-deinstallieren)
    ../deinstallieren.command
    ;;
*-installieren)
    setup=$(ls ./*-Setup.exe)
    powershell -NoProfile -Command "\$p = Start-Process '$setup' '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=..\\setup.log' -Wait -PassThru; exit \$p.ExitCode"
    netsh advfirewall firewall show rule name="TimberTalk Handy-Zugang"
    ;;
*-deinstallieren)
    # Der Uninstaller kopiert sich in einen anderen Ordner; Start-Process -Wait wartet auch darauf.
    powershell -NoProfile -Command "Start-Process 'C:\\Program Files\\TimberTalk\\unins000.exe' '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait"
    if netsh advfirewall firewall show rule name="TimberTalk Handy-Zugang"; then
        echo "Die Firewall-Regel ist noch da." && exit 1
    fi
    ;;
esac
