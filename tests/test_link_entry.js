"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const technicalHost = "aelprod-aelita-production.msk1.amvera.tech";
const script = readFileSync(join(__dirname, "../assets/home.js"), "utf8");

function entry(clipboard) {
  const fieldEvents = {};
  const formEvents = {};
  const state = {};
  const field = {
    value: "",
    maxLength: 1600,
    setAttribute(name, value) { this[name] = value; },
    removeAttribute(name) { delete this[name]; },
    focus() { state.focused = true; },
    addEventListener(name, callback) { fieldEvents[name] = callback; },
  };
  const feedback = { dataset: {} };
  const submit = {};
  const paste = { addEventListener(_name, handler) { this.click = handler; } };
  const clear = { addEventListener(_name, handler) { this.click = handler; } };
  const form = {
    dataset: { shortHosts: "aelprod.ru " + technicalHost },
    addEventListener(name, callback) { formEvents[name] = callback; },
  };
  const elements = {
    "#link-entry": form,
    "#link": field,
    "#submit-link": submit,
    "#paste-link": paste,
    "#clear-link": clear,
    "#link-feedback": feedback,
  };
  vm.runInNewContext(script, {
    URL,
    navigator: { clipboard },
    document: { querySelector(selector) { return elements[selector]; } },
    window: {
      location: { hostname: "aelprod.ru" },
      addEventListener() {},
    },
  });
  return {
    field, form, button: submit, paste, clear, feedback, state,
    enter(value) { field.value = value; fieldEvents.input(); },
    submit() { formEvents.submit({ preventDefault() { state.prevented = true; } }); },
  };
}

test("short codes and issued URLs retain the ordinary verification submit", () => {
  for (const address of ["od-tg", "aelprod.ru/od-tg", "https://" + technicalHost + "/od-tg",
                         "https://aelprod.ru/check/od-tg?shortened=1"]) {
    const ui = entry();
    ui.enter(address);
    assert.equal(ui.button.textContent, "Проверить");
    assert.equal(ui.form.action, "/check");
    assert.equal(ui.form.method, "get");
    ui.submit();
    assert.deepEqual(ui.state, {});
  }
});

test("external URL posts to the public form and retains query and fragment", () => {
  const ui = entry();
  const destination = "https://t.me/aelita_production?start=campaign%2B1#post";
  ui.enter(destination);
  assert.equal(ui.button.textContent, "Сократить");
  assert.equal(ui.form.action, "/api/shorten");
  assert.equal(ui.form.method, "post");
  assert.equal(ui.field.value, destination);
  ui.submit();
  assert.deepEqual(ui.state, {});
});

test("an external address without a scheme still uses the public form", () => {
  const ui = entry();
  ui.enter("vk.com/video-1_2?list=test");
  ui.submit();
  assert.equal(ui.form.action, "/api/shorten");
  assert.equal(ui.field.value, "vk.com/video-1_2?list=test");
});

test("invalid addresses never get submitted in the public verification query", () => {
  for (const address of ["ftp://example.org/a", "https://name:password@example.org/", "https:///example.org", "broken address"]) {
    const ui = entry();
    ui.enter(address);
    ui.submit();
    assert.deepEqual(ui.state, { prevented: true, focused: true });
    assert.equal(ui.field["aria-invalid"], "true");
    assert.match(ui.feedback.textContent, /Вставьте адрес/);
  }
});

test("paste detects a short link and clear restores the default action", async () => {
  const ui = entry({ async readText() { return "  aelprod.ru/ab12cd\n"; } });
  await ui.paste.click();
  assert.equal(ui.field.value, "aelprod.ru/ab12cd");
  assert.equal(ui.button.textContent, "Проверить");
  assert.equal(ui.paste.hidden, true);
  ui.clear.click();
  assert.equal(ui.field.value, "");
  assert.equal(ui.button.textContent, "Сократить");
  assert.equal(ui.paste.hidden, false);
  assert.equal(ui.clear.hidden, true);
});

test("the compact address is shown without HTTPS and copied with it", async () => {
  const copyScript = readFileSync(join(__dirname, "../assets/copy-link.js"), "utf8");
  const fullAddress = "https://aelprod.ru/k5m8p2";
  const field = { value: fullAddress };
  const feedback = {};
  let onClick;
  let onShare;
  let copied;
  let shared;
  const elements = {
    "#copy-public-link": { addEventListener(_name, fn) { onClick = fn; } },
    "#share-public-link": { addEventListener(_name, fn) { onShare = fn; } },
    "#public-short-url": field,
    "#public-copy-feedback": feedback,
  };
  vm.runInNewContext(copyScript, {
    document: { querySelector(selector) { return elements[selector]; } },
    navigator: {
      clipboard: { async writeText(value) { copied = value; } },
      async share({url}) { shared = url; },
    },
  });
  assert.equal(field.value, "aelprod.ru/k5m8p2");
  await onClick();
  assert.equal(copied, fullAddress);
  await onShare();
  assert.equal(shared, fullAddress);
});

const utm = require("../assets/utm.js");
const values = {utm_source:"telegram", utm_medium:"social", utm_campaign:"Кино 20"};

test("UTM builder preserves checkout options and replaces all copies of existing tags", () => {
  for (const attendance of ["online","offline"]) {
    const base = "https://aelita-production.ru/tickets-buy/?performance=oderzhimost-2026-12-20" +
      "&attendance=" + attendance + "&clckid=dd7a1480&utm_source=old&UTM_SOURCE=stale&utm_term=old";
    const out = new URL(utm.build(base, values));
    assert.deepEqual([...out.searchParams], [
      ["performance","oderzhimost-2026-12-20"],["attendance",attendance],["clckid","dd7a1480"],
      ["utm_source","telegram"],["utm_medium","social"],["utm_campaign","Кино_20"],
    ]);
    assert.equal(utm.build(out.href,values),out.href);
    assert.equal(utm.parse(out.href).tags.utm_campaign,"Кино_20");
  }
});

test("UTM builder retains external path, query encoding and fragment", () => {
  const out = utm.build("example.org/path?v=a%20b&x=%2B&v=3#page",{
    ...values, utm_campaign:"kino", utm_content:"post 2", utm_term:"t-1",
  });
  assert.equal(out, "https://example.org/path?v=a%20b&x=%2B&v=3&utm_source=telegram&utm_medium=social&utm_campaign=kino&utm_content=post_2&utm_term=t-1#page");
});

test("UTM builder offers five channels without sending to a server", () => {
  for (const key of ["telegram","vk","email","print","partner"]) {
    const [source, medium] = utm.presets[key];
    const out = utm.build("aelita-production.ru", {...values,utm_source:source,utm_medium:medium});
    assert.ok(out.includes("utm_source="+source+"&utm_medium="+medium));
  }
});

test("UTM builder rejects malformed input and invalid ticket combinations", () => {
  for (const url of ["https://aelprod.ru/x","https://aelita-production.ru/admin/",
                     "http://aelita-production.ru","https://aelita-production.ru/tickets-buy/?attendance=online",
                     "https://aelita-production.ru/?performance=test", "https://user:pass@example.org",
                     "ftp://example.org","https://example.org/"+ "a".repeat(1550)]) {
    assert.throws(() => utm.build(url, values));
  }
  for (const campaign of ["", "a?".repeat(20), "a".repeat(121)]) {
    assert.throws(() => utm.build("https://example.org", {...values,utm_campaign:campaign}));
  }
});
