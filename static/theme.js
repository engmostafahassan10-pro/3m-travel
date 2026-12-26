/* الوضع الليلي + اللغة (عربي/إنجليزي) — بيشتغل على واجهة المكتب وشاشة العميل */
(function () {
  var root = document.documentElement;

  var DICT = {
    "nav.home": ["الرئيسية", "Home"],
    "nav.bookings": ["الحجوزات", "Bookings"],
    "nav.customers": ["العملاء", "Customers"],
    "nav.accounts": ["حسابات العملاء", "Client accounts"],
    "nav.requests": ["طلبات الحجز", "Booking requests"],
    "nav.programs": ["البرامج والأسعار", "Programs"],
    "nav.reports": ["التقارير", "Reports"],
    "nav.posters": ["معرض البوسترات", "Posters"],
    "nav.poster": ["بوستر الرحلات", "Trip poster"],
    "nav.client": ["شاشة العميل", "Client screen"],
    "nav.settings": ["الإعدادات", "Settings"],
    "office.greeting": ["أهلاً يا ", "Welcome, "],
    "office.sub": ["نظرة سريعة على شغل المكتب النهارده", "A quick look at the office today"],
    "office.newBooking": ["حجز جديد", "New booking"],
    "office.newPoster": ["بوستر جديد", "New poster"],
    "office.lock": ["قفل المكتب", "Lock office"],
    "office.report": ["التقرير", "Report"],
    "office.stat.month": ["حجوزات الشهر", "This month"],
    "office.stat.collected": ["إجمالي المقدمات المحصلة", "Collected"],
    "office.stat.due": ["مستحقات عند العملاء", "Outstanding"],
    "office.stat.customers": ["العملاء المسجلين", "Clients"],
    "office.recent": ["آخر الحجوزات", "Recent bookings"],
    "office.allBookings": ["كل الحجوزات", "All bookings"],
    "office.unit.booking": ["حجز", "bookings"],
    "office.unit.client": ["عميل", "clients"],
    "office.dueSoon": ["مستحقات قربت تستحق", "Payments due soon"],
    "office.noBookings": ["لسه مفيش حجوزات. ابدأ بأول حجز من زرار «حجز جديد».", "No bookings yet. Start with «New booking»."],
    "office.noDue": ["مفيش مستحقات. تمام!", "Nothing due. All good!"],
    "client.account": ["حسابي وحجوزاتي", "My account & bookings"],
    "client.title": ["برامج العمرة", "Umrah programs"],
    "client.lead": ["اختار البوستر، وبعدها تشوف برامجه وأسعاره · السعر للفرد في الغرفة", "Pick a poster, then see its programs and prices · price per person per room"],
    "client.login": ["دخول", "Sign in"],
    "client.register": ["تسجيل", "Sign up"],
    "client.myBookings": ["سجل وشوف حجوزاتك", "Track your bookings"],
    "client.waFollow": ["تابعنا على واتساب", "Follow us on WhatsApp"],
    "client.fbFollow": ["تابعنا على فيسبوك", "Follow us on Facebook"],
    "client.install": ["أضف للشاشة الرئيسية", "Add to home screen"],
    "client.print": ["طباعة / حفظ PDF", "Print / save PDF"],
    "client.terms": ["الشروط والمستندات المطلوبة", "Terms & required documents"],
    "client.qrScan": ["امسح الكود وتابع قناة المكتب", "Scan the code to follow the office channel"],
    "client.qrClick": ["أو اضغط هنا", "or tap here"],
    "client.channel": ["قناة الواتس", "WhatsApp channel"],
    "client.footerWa": ["واتساب", "WhatsApp"],
    "client.footerFb": ["فيسبوك", "Facebook"],
    "client.back": ["رجوع", "Back"],
    "client.count": ["برنامج", "programs"]
  };

  function applyLang(lang) {
    var en = lang === "en";
    root.lang = en ? "en" : "ar";
    root.dir = en ? "ltr" : "rtl";
    var nodes = document.querySelectorAll("[data-i18n]");
    for (var i = 0; i < nodes.length; i++) {
      var pair = DICT[nodes[i].getAttribute("data-i18n")];
      if (!pair) continue;
      nodes[i].textContent = en ? pair[1] : pair[0];
    }
    var btns = document.querySelectorAll("[data-lang-toggle]");
    for (var j = 0; j < btns.length; j++) btns[j].setAttribute("aria-label", en ? "التبديل للعربية" : "Switch to English");
    var titles = document.querySelectorAll("[data-i18n-title]");
    for (var k = 0; k < titles.length; k++) {
      var p2 = DICT[titles[k].getAttribute("data-i18n-title")];
      if (p2) titles[k].setAttribute("title", en ? p2[1] : p2[0]);
    }
  }

  function applyTheme(theme) {
    root.setAttribute("data-theme", theme === "dark" ? "dark" : "light");
    var btns = document.querySelectorAll("[data-theme-toggle]");
    for (var i = 0; i < btns.length; i++) {
      btns[i].setAttribute("aria-label", theme === "dark" ? "الوضع النهاري" : "الوضع الليلي");
      btns[i].classList.toggle("is-dark", theme === "dark");
    }
  }

  function get(k, dflt) {
    try { return localStorage.getItem(k) || dflt; } catch (e) { return dflt; }
  }
  function set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }

  // معاينة: يمكن تثبيت الحالة من الرابط ?theme=dark&lang=en
  var qs = new URLSearchParams(location.search);
  var theme = qs.get("theme") || get("m3_theme", "light");
  var lang = qs.get("lang") || get("m3_lang", "ar");

  applyTheme(theme);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () { applyLang(lang); });
  } else {
    applyLang(lang);
  }

  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-theme-toggle]");
    if (t) {
      e.preventDefault();
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next); set("m3_theme", next); return;
    }
    var l = e.target.closest("[data-lang-toggle]");
    if (l) {
      e.preventDefault();
      var nl = root.lang === "en" ? "ar" : "en";
      applyLang(nl); set("m3_lang", nl); return;
    }
  });
})();
