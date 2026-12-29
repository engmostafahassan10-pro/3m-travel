/* الوضع الليلي + اللغة (عربي/إنجليزي) — بيشتغل على واجهة المكتب وشاشة العميل */
(function () {
  var root = document.documentElement;
  var EN = window.M3_EN || {};
  var ATTRS = ["placeholder", "title", "aria-label", "alt", "data-msg", "data-label"];
  var MONTHS = {
    "يناير": "January", "فبراير": "February", "مارس": "March", "أبريل": "April",
    "مايو": "May", "يونيو": "June", "يوليو": "July", "أغسطس": "August",
    "سبتمبر": "September", "أكتوبر": "October", "نوفمبر": "November", "ديسمبر": "December"
  };
  var HIJRI = {
    "محرم": "Muharram", "صفر": "Safar", "ربيع الأول": "Rabi al-Awwal", "ربيع الآخر": "Rabi al-Thani",
    "جمادى الأولى": "Jumada al-Awwal", "جمادى الآخرة": "Jumada al-Thani", "رجب": "Rajab",
    "شعبان": "Shaaban", "رمضان": "Ramadan", "شوال": "Shawwal",
    "ذو القعدة": "Dhul Qadah", "ذو الحجة": "Dhul Hijjah"
  };
  var MONTHS_ALL = {};
  (function () {
    var k;
    for (k in HIJRI) MONTHS_ALL[k] = HIJRI[k];
    for (k in MONTHS) MONTHS_ALL[k] = MONTHS[k];
  })();
  // ترجمة أي نص فيه اسم شهر (ميلادي أو هجري) أو كلمة «العودة»
  var PHRASES = {
    "تحديث الإصدار السادس": "Edition 6 update",
    "الإصدار السادس": "Edition 6", "الإصدار السابع": "Edition 7", "الإصدار الثامن": "Edition 8",
    "رحلات رمضان": "Ramadan trips", "رحلات يناير": "January trips",
    "مصر للطيران": "EgyptAir", "طيران سعودي": "Saudia", "الطيران السعودي": "Saudia",
    "مكتب 3M للسياحة": "3M Travel"
  };
  function monthize(key) {
    var out = key, changed = false, m;
    for (m in PHRASES) {
      if (out.indexOf(m) !== -1) { out = out.split(m).join(PHRASES[m]); changed = true; }
    }
    for (m in MONTHS_ALL) {
      if (out.indexOf(m) !== -1) { out = out.split(m).join(MONTHS_ALL[m]); changed = true; }
    }
    if (out.indexOf("العودة") !== -1) { out = out.split("العودة").join("return"); changed = true; }
    if (out.indexOf("عودة") !== -1) { out = out.split("عودة").join("return"); changed = true; }
    if (out.indexOf("أو") !== -1 && /[0-9\u0660-\u0669]/.test(out)) {
      out = out.replace(/\s+أو\s+/g, " or "); changed = true;
    }
    return changed ? out : null;
  }
  var RULES = [
    [/^أهلاً يا\s*(.*)$/, function (m) { return "Welcome, " + m[1]; }],
    [/^أهلاً\s+(.+)$/, function (m) { return "Welcome, " + m[1]; }],
    [/^([\u0660-\u0669]+)\s*برنامج$/, function (m) { return arDigits(m[1]) + " programs"; }],
    [/^([\u0660-\u0669]+)\s*حجز$/, function (m) { return arDigits(m[1]) + " bookings"; }],
    [/^(\d+)\s*برنامج$/, function (m) { return m[1] + (m[1] === "1" ? " program" : " programs"); }],
    [/^(\d+)\s*حجز$/, function (m) { return m[1] + (m[1] === "1" ? " booking" : " bookings"); }],
    [/^(\d+)\s*عميل$/, function (m) { return m[1] + (m[1] === "1" ? " client" : " clients"); }],
    [/^اختار البرنامج والغرفة وعدد الأفراد — المكتب هيراجع الطلب ويتواصل معاك على (.+)\.$/,
      function (m) { return "Choose the program, the room and the number of travellers — the office reviews the request and contacts you on " + m[1] + "."; }],
    [/^لو في أي استفسار عن الحجز، كلّم المكتب على (\S+) وقول لهم كود الحجز (\S+)\.$/,
      function (m) { return "If you have any question about the booking, call the office on " + m[1] + " and give them the booking code " + m[2] + "."; }],
    [/^(\d+)\s*عميل مسجل$/, function (m) { return m[1] + " clients registered"; }],
    [/^(\d+)\s*ك\.ب$/, function (m) { return m[1] + " KB"; }],
    [/^(\d+)\s*يوم$/, function (m) { return m[1] + " days"; }],
    [/^(\d+)\s*حجز — إجمالي ([\d,]+) ج\.م$/, function (m) { return m[1] + " bookings — total " + m[2] + " EGP"; }],
    [/^حجوزات شهر (.+)$/, function (m) { return "Bookings · " + m[1].replace(/[ء-ي]+/g, function (w) { return MONTHS[w] || w; }); }],
    [/^([\d,]+)\s*ج\.م$/, function (m) { return m[1] + " EGP"; }],
    [/^([\u0660-\u0669\u066c,]+)\s*ج\.م$/, function (m) { return m[1] + " EGP"; }],
    [/^(.*) · جواز (.+)$/, function (m) { return m[1] + " · Passport " + m[2]; }],
    [/^حجز\s+(BK-\d+)$/, function (m) { return "Booking " + m[1]; }],
    [/^طلب رقم (\d+) · (.*)$/, function (m) { return "Request no. " + m[1] + " · " + m[2]; }],
    [/^·\s*جواز\s+(.*)$/, function (m) { return "· Passport " + m[1]; }],
    [/^الطفل بدون سرير \(من ٢ إلى ١٢ سنة\) (.*) · الرضيع أقل من سنتين (.*) · تذكرة الطيران (.*)$/,
      function (m) { return "Child without bed (2 to 12 years) " + egp(m[1]) + " · Infant under 2 " + egp(m[2]) + " · Flight ticket " + egp(m[3]); }],
    [/^(\d+)\s*برنامج في (\d+) بوستر · (\d+) متاح للعملاء · (\d+) اكتمل العدد · (\d+) منتهي$/,
      function (m) { return m[1] + " programs across " + m[2] + " posters · " + m[3] + " available to clients · " + m[4] + " full · " + m[5] + " expired"; }],
    [/^(\d+)\s*بوستر محفوظ · (.+)$/, function (m) { return m[1] + " posters saved · " + lookup(m[2]); }],
    [/^([\u0660-\u0669]+)\s*يوم$/, function (m) { return arDigits(m[1]) + " days"; }],
    [/^بوستر: (.+)$/, function (m) { return "Poster: " + lookup(m[1]); }],
    [/^([\u0660-\u0669]+)\s*برنامج · السعر للفرد في الغرفة · اختار البرنامج اللي يناسبك واضغط «(احجز الآن|اطلب الحجز)»$/,
      function (m) {
        return arDigits(m[1]) + " programs · price per person in the room · pick the program that suits you and tap \u201c" +
          (m[2] === "احجز الآن" ? "Book now" : "Request booking") + "\u201d";
      }],
    [/^الطفل بدون سرير \(من ٢ إلى ١٢ سنة\)\s*(.+?)\s*·\s*الرضيع أقل من سنتين\s*(.+?)\s*·\s*تذكرة الطيران\s*(.+)$/,
      function (m) { return "Child without bed (2 to 12 years) " + egp(m[1]) + " · Infant under 2 " + egp(m[2]) + " · Flight ticket " + egp(m[3]); }],
    [/^الطفل بدون سرير \(من ٢ إلى ١٢ سنة\)\s*(.+?)\s*·\s*الرضيع أقل من سنتين\s*(.+)$/,
      function (m) { return "Child without bed (2 to 12 years) " + egp(m[1]) + " · Infant under 2 " + egp(m[2]); }],
    // «اقتصادي — ١٥ يوم» وباقي عناوين البرامج اللي فيها المستوى والمدة
    [/^(.+?)\s*—\s*([\d\u0660-\u0669]+)\s*يوم$/, function (m) { return lookup(m[1]) + " — " + arDigits(m[2]) + " days"; }]
  ];

  var NORM = {};
  for (var k0 in EN) { NORM[k0.replace(/\s+/g, " ").trim()] = EN[k0]; }

  // قاموس الترجمة بيتحمّل بس لما اللغة إنجليزي (بيوفر ~54 كيلو في كل فتحة للمصري).
  // لو المستخدم حوّل لإنجليزي بعد التحميل، بنجيبه وقتها ونطبّق.
  function refreshDict() {
    EN = window.M3_EN || {};
    NORM = {};
    for (var k1 in EN) { NORM[String(k1).replace(/\s+/g, " ").trim()] = EN[k1]; }
  }
  var i18nLoading = false;
  function ensureI18n(cb) {
    if (window.M3_EN) { refreshDict(); cb(); return; }
    if (i18nLoading) { setTimeout(function () { ensureI18n(cb); }, 120); return; }
    var m = document.querySelector('meta[name="m3-i18n"]');
    var s = document.createElement('script');
    i18nLoading = true;
    s.src = (m && m.getAttribute('content')) || '/i18n.js';
    s.onload = function () { i18nLoading = false; refreshDict(); cb(); };
    s.onerror = function () { i18nLoading = false; cb(); };
    document.head.appendChild(s);
  }

  function egp(s) {
    return arDigits(String(s).replace(/\s*ج\.م/g, " EGP").replace(/\s*جنيه/g, " EGP"));
  }

  function arDigits(s) {
    return String(s).replace(/[\u0660-\u0669]/g, function (d) { return String(d.charCodeAt(0) - 0x0660); });
  }

  function lookup(key) {
    if (EN[key]) return EN[key];
    var nk = key.replace(/\s+/g, " ").trim();
    if (NORM[nk]) return NORM[nk];
    for (var i = 0; i < RULES.length; i++) {
      var m = key.match(RULES[i][0]);
      if (m) return RULES[i][1](m);
    }
    var mz = monthize(key);
    if (mz) return mz;
    return key;
  }

  // الأرقام بتتبع اللغة: عربي -> ٠١٢٣ ، إنجليزي -> 0123
  function convDigits(str, en) {
    if (en) {
      return str.replace(/[\u0660-\u0669]/g, function (d) { return String(d.charCodeAt(0) - 0x0660); })
                .replace(/\u066c/g, ",");
    }
    var keep = [];
    // الصفر لوحده بيفضل 0 عشان ما يبانش نقطة أو علامة
    str = str.replace(/([A-Za-z])(\d+)|(\d+)([A-Za-z])|\d{9,}|(^|[^\d])0(?![\d])/g, function (m) {
      keep.push(m);
      return String.fromCharCode(0xE000 + keep.length - 1);
    });
    str = str.replace(/\d/g, function (d) { return String.fromCharCode(0x0660 + (+d)); })
             .replace(/,/g, "\u066c");
    return str.replace(/[\uE000-\uF8FF]/g, function (ch) { return keep[ch.charCodeAt(0) - 0xE000]; });
  }

  var UNITS = { "حجز": ["booking", "bookings"], "عميل": ["client", "clients"], "برنامج": ["program", "programs"] };

  function unitText(node, key) {
    var p = node.parentNode;
    var holder = (p && p.parentElement) ? p.parentElement : p;
    var txt = holder ? holder.textContent : "";
    var m = txt.match(/\d+/);
    var n = m ? parseInt(m[0], 10) : 0;
    return UNITS[key][n === 1 ? 0 : 1];
  }

  var textOrig = new Map();   // عقد النص: النص العربي الأصلي
  var attrOrig = new Map();   // العنصر: {attr: original}

  function walk(node, apply) {
    // النصوص
    var tw = document.createTreeWalker(node, NodeFilter.SHOW_TEXT, null, false);
    var n;
    while ((n = tw.nextNode())) {
      var p = n.parentNode;
      if (!p || /^(SCRIPT|STYLE|NOSCRIPT)$/.test(p.nodeName)) continue;
      if (p.closest && p.closest('[data-latin]')) continue;  // أرقام إصدار تفضل لاتيني
      if (!textOrig.has(n)) textOrig.set(n, n.nodeValue);
      var orig = textOrig.get(n);
      var key = orig.trim();
      if (!key) continue;
      var out = apply ? (UNITS[key] ? unitText(n, key) : lookup(key)) : key;
      var val = out !== key ? orig.replace(key, out) : orig;
      n.nodeValue = convDigits(val, apply && root.lang === "en");
    }
    // الخصائص
    var els = node.querySelectorAll ? node.querySelectorAll("*") : [];
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      var store = attrOrig.get(el) || {};
      for (var a = 0; a < ATTRS.length; a++) {
        var at = ATTRS[a];
        var v = el.getAttribute(at);
        if (v === null) continue;
        if (!(at in store)) { store[at] = v; attrOrig.set(el, store); }
        var src = store[at];
        var k = src.trim();
        if (!k) continue;
        var o = apply ? lookup(k) : k;
        el.setAttribute(at, o === k ? src : o);
      }
      // أزرار فيها أيقونة + نص: بنترجم النص بس (اتعمل فوق)
    }
    if (node.title) {
      if (!attrOrig.has(node)) attrOrig.set(node, {});
    }
  }

  function applyTheme(theme, persist) {
    root.setAttribute("data-theme", theme);
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "dark" ? "#000000" : "#0B3C6B");
    if (persist !== false) { try { localStorage.setItem("m3_theme", theme); } catch (e) {} }
    var btns = document.querySelectorAll("[data-theme-toggle]");
    for (var i = 0; i < btns.length; i++) {
      btns[i].classList.toggle("is-dark", theme === "dark");
      btns[i].setAttribute("aria-label", theme === "dark" ? "الوضع النهاري" : "الوضع الليلي");
    }
  }

  function applyLang(lang) {
    var en = lang === "en";
    root.lang = en ? "en" : "ar";
    root.dir = en ? "ltr" : "rtl";
    try { localStorage.setItem("m3_lang", lang); } catch (e) {}
    try { document.cookie = "m3_lang=" + lang + ";path=/;max-age=31536000;samesite=lax"; } catch (e) {}
    if (en) {
      ensureI18n(function () {
        walk(document.body, true);
        document.title = lookup(document.title.trim());
      });
    } else {
      walk(document.body, false);
    }
    var btns = document.querySelectorAll("[data-lang-toggle]");
    for (var i = 0; i < btns.length; i++) {
      btns[i].setAttribute("aria-label", en ? "Switch to Arabic" : "Switch to English");
    }
  }

  function param(name) {
    var m = location.search.match(new RegExp("[?&]" + name + "=([^&]+)"));
    return m ? decodeURIComponent(m[1]) : null;
  }

  function stored(key, fallback) {
    try { return localStorage.getItem(key) || fallback; } catch (e) { return fallback; }
  }

  var sysDark = false;
  try { sysDark = !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches); } catch (e) {}
  var theme = param("theme") || stored("m3_theme", sysDark ? "dark" : "light");
  var lang = param("lang") || stored("m3_lang", "ar");
  applyTheme(theme, !!param("theme") || false); // الوضع بيتطبق على طول قبل الرسم
  // لو المستخدم مختارش وضع بنفسه، نتابع وضع الموبايل نفسه
  try {
    var mq = window.matchMedia("(prefers-color-scheme: dark)");
    var onSys = function (e) {
      var chosen = null;
      try { chosen = localStorage.getItem("m3_theme"); } catch (err) {}
      if (!chosen) applyTheme(e.matches ? "dark" : "light", false);
    };
    if (mq.addEventListener) mq.addEventListener("change", onSys);
    else if (mq.addListener) mq.addListener(onSys);
  } catch (e) {}
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () { applyLang(lang); });
  } else {
    applyLang(lang);
  }

  document.addEventListener("click", function (ev) {
    var t = ev.target.closest ? ev.target.closest("[data-theme-toggle]") : null;
    if (t) {
      ev.preventDefault();
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next);
      return;
    }
    var l = ev.target.closest ? ev.target.closest("[data-lang-toggle]") : null;
    if (l) {
      ev.preventDefault();
      applyLang(root.lang === "en" ? "ar" : "en");
    }
  }, false);

  // نصوص جاهزة للاستخدام من السكربتات التانية
  window.M3T = function (s) { return root.lang === "en" ? lookup(String(s)) : String(s); };
})();
