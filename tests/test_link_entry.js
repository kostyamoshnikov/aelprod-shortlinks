"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const technicalHost = "aelprod-aelita-production.msk1.amvera.tech";
const script = readFileSync(join(__dirname, "../assets/home.js"), "utf8");

function entry() {
  const fieldEvents = {};
  const formEvents = {};
  const field = {
    value: "",
    setCustomValidity(message) { this.error = message; },
    reportValidity() {},
    addEventListener(name, callback) { fieldEvents[name] = callback; },
  };
  const shorten = {};
  const verify = { type: "submit" };
  const state = {};
  const form = {
    dataset: { shortHosts: "aelprod.ru " + technicalHost },
    addEventListener(name, callback) { formEvents[name] = callback; },
  };
  const elements = {
    "#link-entry": form,
    "#link": field,
    "#prepare-short-link": shorten,
    "#verify-short-link": verify,
  };
  vm.runInNewContext(script, {
    URL,
    document: { querySelector(selector) { return elements[selector]; } },
    window: {
      location: { hostname: "aelprod.ru", assign(path) { state.path = path; } },
      addEventListener() {},
    },
    sessionStorage: { setItem(key, value) { state[key] = value; } },
  });
  return {
    field, shorten, verify, state,
    enter(value) { field.value = value; fieldEvents.input(); },
    submit() { formEvents.submit({ preventDefault() { state.prevented = true; } }); },
  };
}

test("short codes and issued URLs retain the ordinary verification submit", () => {
  for (const address of ["od-tg", "aelprod.ru/od-tg", "https://" + technicalHost + "/od-tg"]) {
    const ui = entry();
    ui.enter(address);
    assert.equal(ui.verify.disabled, false);
    assert.equal(ui.shorten.type, "button");
    ui.submit();
    assert.deepEqual(ui.state, {});
  }
});

test("external URL submits to the authenticated cabinet and retains query and fragment", () => {
  const ui = entry();
  const destination = "https://t.me/aelita_production?start=campaign%2B1#post";
  ui.enter(destination);
  assert.equal(ui.shorten.disabled, false);
  assert.equal(ui.shorten.type, "submit");
  assert.equal(ui.verify.disabled, true);
  ui.submit();
  assert.deepEqual(ui.state, {
    prevented: true,
    "aelprod:pending-destination": destination,
    path: "/admin/",
  });
});

test("an external address without a scheme defaults to HTTPS", () => {
  const ui = entry();
  ui.enter("vk.com/video-1_2?list=test");
  ui.submit();
  assert.equal(ui.state["aelprod:pending-destination"], "https://vk.com/video-1_2?list=test");
});

test("invalid addresses never get submitted in the public verification query", () => {
  for (const address of ["ftp://example.org/a", "https://name:password@example.org/", "https:///example.org", "broken address"]) {
    const ui = entry();
    ui.enter(address);
    ui.submit();
    assert.deepEqual(ui.state, { prevented: true });
    assert.match(ui.field.error, /Вставьте адрес/);
  }
});
