#!/usr/bin/env python3
"""تعديلات الغلاف الأصلي (أندرويد) — بتتشغّل على سيرفر البناء بعد cap sync.

الهدف: مفيش أي فاصل أسود/أبيض قبل شاشة البداية.
1) شاشة الإقلاع بقت كحلي #0B3C6B + اللوجو (في الوضع العادي والليلي).
2) خلفية الـWebView كحلي، فأي لحظة قبل أول رسم بتبان بنفس لون التطبيق.
3) أندرويد 12+ : لون شاشة النظام كحلي برضه.

مش بيلمس أي حاجة تانية في التطبيق.
"""
import glob
import os
import re
import shutil

NAVY = "#0B3C6B"
RES = "android/app/src/main/res"
HERE = os.path.dirname(os.path.abspath(__file__))


def log(*a):
    print("[native-patch]", *a)


# 1) شاشة الإقلاع: بتتولّد من assets/splash.png و assets/splash-dark.png
#    عن طريق `npx @capacitor/assets generate` — كحلي + اللوجو في الوضعين.
#    (مفيش لمس لصور res هنا عشان مايحصلش تعارض موارد مكررة)

# 2) اللون الكحلي في colors.xml
cpath = os.path.join(RES, "values", "colors.xml")
if not os.path.exists(cpath):
    open(cpath, "w", encoding="utf-8").write(
        '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n</resources>\n'
    )
s = open(cpath, encoding="utf-8").read()
if "m3navy" not in s:
    s = s.replace(
        "</resources>", '    <color name="m3navy">%s</color>\n</resources>' % NAVY
    )
    open(cpath, "w", encoding="utf-8").write(s)
    log("colors: m3navy added")

# 3) الثيم
spath = os.path.join(RES, "values", "styles.xml")
s = open(spath, encoding="utf-8").read()

m = re.search(r'(<style name="AppTheme\.NoActionBarLaunch"[^>]*>)(.*?)(</style>)', s, re.S)
if m:
    body = m.group(2)
    add = ""
    if "windowSplashScreenBackground" not in body:
        add += '        <item name="windowSplashScreenBackground">@color/m3navy</item>\n'
    if "android:windowBackground" not in body:
        add += '        <item name="android:windowBackground">@drawable/splash</item>\n'
    s = s[: m.start(2)] + body + add + s[m.end(2):]
    log("styles: launch theme -> navy splash")
else:
    log("!! launch theme not found")

m2 = re.search(r'(<style name="AppTheme\.NoActionBar"[^>]*>)(.*?)(</style>)', s, re.S)
if m2 and "android:windowBackground" not in m2.group(2):
    s = s[: m2.start(2)] + m2.group(2) + '        <item name="android:windowBackground">@color/m3navy</item>\n' + s[m2.end(2):]
    log("styles: NoActionBar window background -> navy")
open(spath, "w", encoding="utf-8").write(s)

# 4) خلفية الـWebView كحلية
java = "android/app/src/main/java/com/m3travel/app/MainActivity.java"
kt = "android/app/src/main/java/com/m3travel/app/MainActivity.kt"
if os.path.exists(java):
    open(java, "w", encoding="utf-8").write(
        """package com.m3travel.app;

import android.graphics.Color;
import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // خلفية الـWebView بنفس لون التطبيق: مفيش سواد قبل ما الصفحة ترسم
        try {
            getBridge().getWebView().setBackgroundColor(Color.parseColor("%s"));
        } catch (Throwable ignored) { }
    }
}
"""
        % NAVY
    )
    log("MainActivity.java patched")
elif os.path.exists(kt):
    open(kt, "w", encoding="utf-8").write(
        """package com.m3travel.app

import android.graphics.Color
import android.os.Bundle
import com.getcapacitor.BridgeActivity

class MainActivity : BridgeActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // خلفية الـWebView بنفس لون التطبيق: مفيش سواد قبل ما الصفحة ترسم
        try {
            bridge.webView.setBackgroundColor(Color.parseColor("%s"))
        } catch (e: Throwable) { }
    }
}
"""
        % NAVY
    )
    log("MainActivity.kt patched")
else:
    log("!! MainActivity not found")

# 5) رقم الإصدار
g = "android/app/build.gradle"
if os.path.exists(g):
    s = open(g, encoding="utf-8").read()
    s2 = re.sub(r"versionCode\s+\d+", "versionCode 2", s, count=1)
    s2 = re.sub(r'versionName\s+"[^"]*"', 'versionName "1.1.0"', s2, count=1)
    open(g, "w", encoding="utf-8").write(s2)
    log("build.gradle: versionName 1.1.0 / versionCode 2")

log("done")
