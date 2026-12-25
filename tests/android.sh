#!/bin/bash
# 在已開啟的模擬器安裝 APK 並執行測試
PKG=io.github.wongsir1011.videodownloader
adb install -g "$(find apk -name '*x86_64-debug.apk')" || exit 1
adb install "$(find apk -name '*androidTest.apk')" || exit 1
adb shell am instrument -w $PKG.test/androidx.test.runner.AndroidJUnitRunner | tee result.txt
adb pull /sdcard/Android/data/$PKG/files/screen.png . || true
adb logcat -d -t 3000 > logcat.txt
grep -q "^OK (" result.txt
