package com.m3travel.app;

import android.graphics.Color;
import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // خلفية الـWebView بنفس لون التطبيق: مفيش سواد قبل ما الصفحة ترسم
        try {
            getBridge().getWebView().setBackgroundColor(Color.parseColor("#0B3C6B"));
        } catch (Throwable ignored) { }
    }
}
