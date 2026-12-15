"use strict";

// Keep the original query bytes of unrelated parameters, including %20 vs +.
const UTM = (() => {
  const keys = ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"];
  const presets = {
    telegram: ["telegram", "social"], vk: ["vk", "social"], email: ["newsletter", "email"],
    print: ["poster", "qr"], partner: ["partner", "referral"], site: ["site", "referral"],
  };
  const clean = text => text.trim().replace(/\s+/gu, "_");
  function parse(raw) {
    const input = raw.trim();
    if (!input) throw Error("Вставьте адрес страницы.");
    const absolute = /^[a-z][a-z0-9+.-]*:\/\//i.test(input) ? input : "https://" + input;
    if (!/^https?:\/\/[^/]/i.test(absolute) || /[\s\\]/u.test(absolute)) throw Error("Проверьте адрес страницы.");
    let url;
    try { url = new URL(absolute); } catch { throw Error("Проверьте адрес страницы."); }
    const host = url.hostname.replace(/\.$/, "");
    if (url.username || url.password || !host.includes(".") || /^(localhost|127\.|0\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(host))
      throw Error("Укажите публичный адрес без логина и пароля.");
    if (["aelprod.ru","aelprod-aelita-production.msk1.amvera.tech"].includes(host))
      throw Error("Вставьте исходный адрес страницы до сокращения.");
    const tags = {}, rest = [];
    for (const pair of url.search.slice(1).split("&")) {
      if (!pair) continue;
      const entry = new URLSearchParams(pair).entries().next().value;
      if (entry && keys.includes(entry[0].toLowerCase())) tags[entry[0].toLowerCase()] = entry[1];
      else rest.push(pair);
    }
    if (host === "aelita-production.ru") {
      if (url.protocol !== "https:" || url.port || url.hash)
        throw Error("Для Аэлиты нужен HTTPS-адрес без фрагмента после #.");
      const other = new URLSearchParams(rest.join("&"));
      const ticket = /^\/(en\/)?tickets-buy\/?$/.test(url.pathname);
      for (const [key, value] of other) {
        const ok = (key === "clckid" && /^[0-9a-f]{8}$/i.test(value)) ||
          (ticket && key === "performance" && /^[a-z0-9](?:[a-z0-9-]{0,94}[a-z0-9])?$/.test(value)) ||
          (ticket && key === "attendance" && /^(online|offline)$/.test(value) && other.has("performance"));
        if (!ok || other.getAll(key).length > 1) throw Error("Проверьте параметры страницы Аэлиты.");
      }
      if (!/^\/[A-Za-z0-9/._~-]*$/.test(url.pathname) || url.pathname.includes("//") ||
          /\/(account|admin|api|auth|go|login|out|redirect|reset)(\/|$)/i.test(url.pathname))
        throw Error("Укажите публичную страницу Аэлиты.");
    }
    return {url, tags, rest};
  }
  function build(raw, values) {
    const {url, rest} = parse(raw);
    for (const [i, key] of keys.entries()) {
      const value = clean(values[key] || "");
      if (!value && i < 3) throw Error("Заполните источник, тип трафика и кампанию.");
      if (!value) continue;
      if (!/^[\p{L}\p{N}_.-]{1,120}$/u.test(value))
        throw Error("Проверьте " + key + ". Допустимы буквы, цифры, дефис, точка и подчёркивание, до 120 знаков.");
      rest.push(key + "=" + encodeURIComponent(value));
    }
    url.search = rest.join("&");
    if (url.href.length > 1600) throw Error("Ссылка с метками длиннее 1600 знаков. Сократите адрес или метки.");
    return url.href;
  }
  return {keys, presets, parse, build};
})();

if (typeof module !== "undefined") module.exports = UTM;
if (typeof document !== "undefined" && (document.getElementById("utm-form") || document.getElementById("with-utm"))) {
  const byId = id => document.getElementById(id);
  const adminSwitch = byId("with-utm");
  const form = adminSwitch ? adminSwitch.form : byId("utm-form");
  const base = adminSwitch ? form.elements.destination : byId("utm-base");
  const preview = byId("generated");
  const fields = UTM.keys.map(byId);
  const presetButtons = form.querySelectorAll("[data-channel]");
  const message = byId("utm-feedback");
  let lastBase = null, lastTags = {}, generated = "", autoCampaign = "", autoSource = "", autoMedium = "";
  const fromAdmin = () => {
    const [source, medium] = UTM.presets[form.elements.channel.value] || ["", ""];
    if (!fields[0].value || fields[0].value === autoSource) fields[0].value = autoSource = source;
    if (!fields[1].value || fields[1].value === autoMedium) fields[1].value = autoMedium = medium;
    if (!fields[2].value || fields[2].value === autoCampaign)
      fields[2].value = autoCampaign = form.elements.campaign.value.replace(/[^\p{L}\p{N}_.-]+/gu, "_").replace(/^_+|_+$/g,"");
  };
  function update() {
    const active = !adminSwitch || adminSwitch.checked;
    if (adminSwitch) byId("admin-utm").hidden = !active;
    fields.forEach((f,i) => { f.disabled = !active; f.required = active && i < 3; });
    message.textContent = "";
    generated = "";
    if (active) {
      const values = Object.fromEntries(fields.map(f => [f.id, f.value]));
      try { generated = UTM.build(base.value, values); }
      catch (error) { message.textContent = error.message; }
    }
    preview.textContent = generated || (active ? "Здесь появится готовый адрес" : "");
    preview.classList.toggle("ready", !!generated);
    for (const b of presetButtons) {
      const pair = UTM.presets[b.dataset.channel];
      b.setAttribute("aria-pressed", String(fields[0].value === pair[0] && fields[1].value === pair[1]));
    }
    if (adminSwitch) {
      base.setCustomValidity(active && !generated ? message.textContent : "");
      base.dataset.effective = active ? generated : base.value.trim();
      base.dispatchEvent(new Event("destinationchange"));
    } else {
      byId("utm-link").value = generated;
      byId("utm-copy").disabled = byId("utm-shorten").disabled = !generated;
    }
  }
  function readExisting() {
    if (lastBase === base.value) {
      if (adminSwitch && adminSwitch.checked) fromAdmin();
      update();
      return;
    }
    lastBase = base.value;
    let tags = {};
    try { tags = UTM.parse(base.value).tags; } catch { /* update displays the problem */ }
    for (const field of fields) {
      if (Object.hasOwn(tags, field.id)) field.value = tags[field.id];
      else if (field.value === lastTags[field.id]) field.value = "";
    }
    lastTags = tags;
    if (fields[3].value || fields[4].value) byId("utm-extra").open = true;
    if (adminSwitch && adminSwitch.checked) fromAdmin();
    update();
  }
  for (const button of presetButtons) button.addEventListener("click", () => {
    const channel = button.dataset.channel;
    [autoSource, autoMedium] = UTM.presets[channel];
    fields[0].value = autoSource;
    fields[1].value = autoMedium;
    if (adminSwitch) form.elements.channel.value = channel;
    update();
  });
  fields.forEach(field => field.addEventListener("input", update));
  base.addEventListener("input", readExisting);
  if (adminSwitch) {
    byId("utm-toggle").hidden = false;
    adminSwitch.addEventListener("change", readExisting);
    for (const f of [form.elements.channel, form.elements.campaign]) f.addEventListener("input", () => {
      if (adminSwitch.checked) { fromAdmin(); update(); }
    });
    form.addEventListener("formdata", event => {
      if (adminSwitch.checked) event.formData.set("destination", generated);
    });
  } else {
    form.hidden = false;
    byId("brand-address").addEventListener("click", () => {
      base.value = "https://aelita-production.ru/";
      readExisting();
    });
    byId("utm-copy").addEventListener("click", async () => {
      if (!generated) return;
      const snapshot = generated;
      try {
        await navigator.clipboard.writeText(snapshot);
        if (snapshot === generated) message.textContent = "Ссылка с метками скопирована.";
      } catch {
        const range = document.createRange();
        range.selectNodeContents(preview);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        message.textContent = "Адрес выделен. Выберите «Копировать».";
      }
    });
  }
  form.addEventListener("submit", event => {
    if (base.value !== lastBase) readExisting();
    else update();
    if ((!adminSwitch || adminSwitch.checked) && !generated) event.preventDefault();
  });
  window.addEventListener("pageshow", readExisting);
  readExisting();
}
