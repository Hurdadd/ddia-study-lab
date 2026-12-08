/* DDIA Study — site behaviour: language + theme toggles, scroll reveal, TOC spy.
   file:// safe: no fetch, no modules, no dependencies. Defaults: EN, light. */
(function(){
  "use strict";
  var root = document.documentElement;
  var LANG_KEY = "ddia-lang", THEME_KEY = "ddia-theme";
  var DEFAULT_LANGS = ["en", "fa"];
  var NAMES = { en: "English", fa: "فارسی", vi: "Tiếng Việt",
                zh: "中文", ar: "العربية", es: "Español", hi: "हिन्दी", pt: "Português" };

  /* A page declares the languages it can show: data-langs="en fa vi". Pages written
     before this attribute existed keep the original fa/en pair, so nothing changes
     for them. A static mirror (/fa/, /vi/) declares one language and keeps it. */
  function langsFor(){
    var attr = (root.getAttribute("data-langs") || "").split(/[\s,]+/).filter(Boolean);
    return attr.length ? attr : DEFAULT_LANGS.slice();
  }
  function dirFor(lang){
    var attr = root.getAttribute("data-dir-" + lang);
    if(attr) return attr;
    return lang === "fa" || lang === "ar" || lang === "he" || lang === "ur" ? "rtl" : "ltr";
  }
  function titleFor(lang){
    return root.getAttribute("data-title-" + lang) || root.getAttribute("data-title-en");
  }
  function applyLang(lang){
    root.setAttribute("lang", lang);
    root.setAttribute("dir", dirFor(lang));
    var t = titleFor(lang);
    if(t) document.title = t;
    document.querySelectorAll("[data-theme-toggle]").forEach(function(btn){
      btn.setAttribute("aria-label", lang === "fa" ? "تغییر حالت روشن و تیره" : "Toggle dark mode");
    });
    document.querySelectorAll("[data-lang-toggle]").forEach(function(btn){
      var names = langsFor().filter(function(l){ return l !== lang; });
      if(names.length) btn.setAttribute("aria-label", "Language: " + (NAMES[names[0]] || names[0]));
    });
    try{ localStorage.setItem(LANG_KEY, lang); }catch(e){}
  }
  function applyTheme(theme){
    if(theme === "dark") root.setAttribute("data-theme", "dark");
    else root.removeAttribute("data-theme");
    try{ localStorage.setItem(THEME_KEY, theme); }catch(e){}
  }
  function init(){
    var savedLang = null, savedTheme = null;
    try{ savedLang = localStorage.getItem(LANG_KEY); savedTheme = localStorage.getItem(THEME_KEY); }catch(e){}
    var browser = [];
    try{
      browser = (navigator.languages || [navigator.language || ""]).map(function(l){ return String(l).toLowerCase(); });
    }catch(e){}
    /* Pages with a static /fa/ mirror take their language from the URL, so a
       crawler and a reader see the same document. Pages without one keep the
       old in-place toggle. */
    var path = location.pathname || "/";
    var onFa = path === "/fa" || path === "/fa/" || path.indexOf("/fa/") === 0;
    var mirrored = root.hasAttribute("data-fa-mirror");
    var available = langsFor();
    var declared = root.getAttribute("data-default-lang");
    var lang;
    if (available.length === 1) lang = available[0];
    else if (onFa) lang = "fa";
    else if (mirrored) lang = "en";
    else if (savedLang && available.indexOf(savedLang) >= 0) lang = savedLang;
    else if (declared && available.indexOf(declared) >= 0) lang = declared;
    else {
      var matches = available.filter(function(l){
        return browser.some(function(b){ return b.indexOf(l) === 0; });
      });
      lang = matches[0] || available[0];
    }
    applyLang(lang);
    applyTheme(savedTheme === "dark" ? "dark" : "light");
    document.querySelectorAll("[data-lang-toggle]").forEach(function(btn){
      btn.addEventListener("click", function(){
        if (mirrored || onFa) {
          var target;
          if (onFa) target = path.replace(/^\/fa(?=\/|$)/, "") || "/";
          else target = path === "/" ? "/fa/" : "/fa" + path;
          location.href = target + (location.search || "") + (location.hash || "");
          return;
        }
        var list = langsFor();
        var i = list.indexOf(root.getAttribute("lang"));
        applyLang(list[(i + 1) % list.length] || list[0]);
      });
    });
    document.querySelectorAll("[data-theme-toggle]").forEach(function(btn){
      btn.addEventListener("click", function(){
        applyTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
      });
    });
  }

  /* entrance: blocks rise once as they enter the viewport */
  function reveal(){
    var els = document.querySelectorAll(".reveal");
    if(!els.length) return;
    if(!("IntersectionObserver" in window) || !window.matchMedia ||
       window.matchMedia("(prefers-reduced-motion: reduce)").matches){
      els.forEach(function(el){ el.classList.add("in"); });
      return;
    }
    var io = new IntersectionObserver(function(entries){
      entries.forEach(function(en){
        if(en.isIntersecting){ en.target.classList.add("in"); io.unobserve(en.target); }
      });
    }, {threshold:.08});
    els.forEach(function(el){ io.observe(el); });
  }

  /* TOC spy: marks the section currently on screen */
  function spy(){
    var toc = document.querySelector(".toc");
    if(!toc || !("IntersectionObserver" in window)) return;
    var links = Array.prototype.slice.call(toc.querySelectorAll('a[href^="#"]'));
    if(!links.length) return;
    var map = {};
    links.forEach(function(a){ map[a.getAttribute("href").slice(1)] = a; });
    var io = new IntersectionObserver(function(entries){
      entries.forEach(function(en){
        if(en.isIntersecting){
          links.forEach(function(a){ a.classList.remove("active"); });
          var a = map[en.target.id];
          if(a) a.classList.add("active");
        }
      });
    }, {rootMargin:"-30% 0px -60% 0px"});
    Object.keys(map).forEach(function(id){
      var s = document.getElementById(id);
      if(s) io.observe(s);
    });
  }

  /* Mobile: keep the table of contents from pushing the chapter below the fold. */
  function mobileToc(){
    var toc = document.querySelector(".toc");
    if(!toc || !window.matchMedia) return;
    if(!toc.id) toc.id = "chapter-toc";
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "toc-toggle";
    btn.setAttribute("aria-controls", toc.id);
    btn.setAttribute("aria-expanded", "false");
    var tocLabels = { en: "Chapter contents", fa: "فهرست مطالب این فصل", vi: "Mục lục chương này" };
    btn.innerHTML = langsFor().map(function(l){
      return '<span class="' + l + '">' + (tocLabels[l] || tocLabels.en) + '</span>';
    }).join('') + '<span class="toc-chevron" aria-hidden="true">▾</span>';
    toc.parentNode.insertBefore(btn, toc);
    var mq = window.matchMedia("(max-width: 980px)");
    function sync(){
      var collapsed = mq.matches && btn.getAttribute("aria-expanded") !== "true";
      toc.classList.toggle("is-collapsed", collapsed);
    }
    btn.addEventListener("click", function(){
      var open = btn.getAttribute("aria-expanded") === "true";
      btn.setAttribute("aria-expanded", open ? "false" : "true");
      sync();
    });
    if(mq.addEventListener) mq.addEventListener("change", sync);
    else if(mq.addListener) mq.addListener(sync);
    sync();
  }

  document.addEventListener("DOMContentLoaded", function(){ init(); reveal(); spy(); mobileToc(); });
})();

/* Original study-site authorship; book and third-party rights remain separate. */
(function(){if(document.body.classList.contains('platform-page'))return;var script=document.querySelector('script[src$="assets/site.js"]');if(!script)return;var base=new URL('../',script.src),p=document.createElement('p');p.className='author-credit';var a=document.createElement('a');a.href=new URL('AUTHORS.md',base).href;a.textContent='hurdad ashouri';p.append('Written by ',a,' · AGPL-3.0-only');document.body.append(p)})();
